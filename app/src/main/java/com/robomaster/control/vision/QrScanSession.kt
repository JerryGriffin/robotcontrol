package com.robomaster.control.vision

import android.annotation.SuppressLint
import android.content.Context
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.graphics.ImageFormat
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import com.robomaster.control.net.QrFromVision

/**
 * 独立的扫码会话（只在"图传没跑、相机空闲"时使用）。
 *
 * 为什么需要它：扫码要读相机画面，但图传启动前必须先填上位机 IP——而扫码的作用
 * 恰恰是把 IP 填进去，于是成了死循环（v0.8.1 的毛病）。
 *
 * 现在两条路并存：
 * - 图传/视觉码流已经在跑 → 借视觉第二会话的帧（`ConsoleViewModel` 里的 scanTick 那条），
 *   不新开相机，符合"相机被占用也能扫"；
 * - 没跑 → 用本类开一个**临时** Preview 会话，只解二维码，扫到/超时/取消就关掉，
 *   相机立刻还给图传。
 *
 * 只取 Y 平面交给 [QrFromVision]，不做 RGB 转换；每 [EVERY_N] 帧试一次。
 */
class QrScanSession(
    private val context: Context,
    private val onResult: (String) -> Unit,
    private val onError: (String) -> Unit = {},
) {

    @Volatile private var running = false
    private var handlerThread: HandlerThread? = null
    private var handler: Handler? = null
    private var device: CameraDevice? = null
    private var reader: ImageReader? = null
    private var session: CameraCaptureSession? = null
    private var frameCount = 0
    private var warned = false

    /** WiFi 相机之类的虚拟设备容易开不出来，优先挑后置；没有就取第一个。 */
    private fun pickCamera(cm: CameraManager): String? {
        val ids = runCatching { cm.cameraIdList }.getOrNull() ?: return null
        for (id in ids) {
            val ch = runCatching { cm.getCameraCharacteristics(id) }.getOrNull() ?: continue
            if (ch.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK) return id
        }
        return ids.firstOrNull()
    }

    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (running) return true
        val cm = context.getSystemService(Context.CAMERA_SERVICE) as? CameraManager ?: return false
        val id = pickCamera(cm) ?: run {
            onError("没有可用摄像头")
            return false
        }
        running = true
        frameCount = 0
        warned = false
        val t = HandlerThread("qr-scan").also { it.start() }
        handlerThread = t
        val h = Handler(t.looper)
        handler = h

        return try {
            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onOpened(d: CameraDevice) {
                    if (!running) {
                        d.close()
                        return
                    }
                    device = d
                    openSession(d, h)
                }

                override fun onDisconnected(d: CameraDevice) {
                    d.close()
                    stop()
                    onError("摄像头被占用或已断开")
                }

                override fun onError(d: CameraDevice, error: Int) {
                    d.close()
                    stop()
                    onError("打开摄像头失败（code=$error）")
                }
            }, h)
            true
        } catch (e: Exception) {
            stop()
            onError("打开摄像头失败: ${e.message}")
            false
        }
    }

    private fun openSession(d: CameraDevice, h: Handler) {
        try {
            // 720p 足够解二维码（QR 版本 1~10），越小越快
            val r = ImageReader.newInstance(1280, 720, ImageFormat.YUV_420_888, 2)
            reader = r
            r.setOnImageAvailableListener({ rd ->
                val image = rd.acquireLatestImage() ?: return@setOnImageAvailableListener
                try {
                    if (!running) return@setOnImageAvailableListener
                    if (++frameCount % EVERY_N != 0) return@setOnImageAvailableListener
                    val text = QrFromVision.decode(image, 1280, 720, targetMax = 720)
                    if (text != null) {
                        running = false
                        onResult(text)
                        stop()
                    }
                } catch (e: Exception) {
                    if (!warned) {
                        warned = true
                        Log.w(TAG, "扫码帧异常: ${e.message}")
                    }
                } finally {
                    image.close()
                }
            }, h)

            @Suppress("DEPRECATION")
            d.createCaptureSession(listOf(r.surface), object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(s: CameraCaptureSession) {
                    if (!running) {
                        s.close()
                        return
                    }
                    session = s
                    try {
                        val req = d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                            addTarget(r.surface)
                            set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                        }.build()
                        s.setRepeatingRequest(req, null, h)
                        Log.i(TAG, "扫码会话就绪 1280×720")
                    } catch (e: Exception) {
                        stop()
                        onError("扫码会话启动失败: ${e.message}")
                    }
                }

                override fun onConfigureFailed(s: CameraCaptureSession) {
                    s.close()
                    stop()
                    onError("扫码会话配置失败")
                }
            }, h)
        } catch (e: Exception) {
            stop()
            onError("扫码会话创建失败: ${e.message}")
        }
    }

    fun stop() {
        running = false
        runCatching { session?.stopRepeating() }
        runCatching { session?.close() }
        session = null
        runCatching { reader?.setOnImageAvailableListener(null, null) }
        runCatching { reader?.close() }
        reader = null
        runCatching { device?.close() }
        device = null
        handlerThread?.let { t ->
            runCatching { t.quitSafely() }
        }
        handlerThread = null
        handler = null
    }

    companion object {
        private const val TAG = "QrScanSession"

        /** 30fps 下每 3 帧解一次 ≈ 10 次/秒，扫得更快 */
        private const val EVERY_N = 3
    }
}
