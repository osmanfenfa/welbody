import { useEffect, useRef, useState } from 'react'
import jsQR from 'jsqr'
import { Camera, CameraOff } from 'lucide-react'

// Reads a staff ID card's QR code with the device camera, or from a handheld
// scanner (which types the code into the text box and presses Enter).
export default function BadgeScanner({ onCode, busy }) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const [cameraOn, setCameraOn] = useState(true)
  const [cameraError, setCameraError] = useState(() => (navigator.mediaDevices?.getUserMedia ? ''
    : 'This browser cannot use the camera here. Use a handheld scanner or open the QR link on a phone.'))
  const [typed, setTyped] = useState('')
  const doneRef = useRef(false)

  useEffect(() => {
    if (!cameraOn || !navigator.mediaDevices?.getUserMedia) return undefined
    let stream
    let frame
    let stopped = false
    doneRef.current = false

    const tick = () => {
      if (stopped) return
      const video = videoRef.current
      const canvas = canvasRef.current
      if (video && canvas && video.readyState === video.HAVE_ENOUGH_DATA) {
        const w = video.videoWidth, h = video.videoHeight
        canvas.width = w; canvas.height = h
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        ctx.drawImage(video, 0, 0, w, h)
        const code = jsQR(ctx.getImageData(0, 0, w, h).data, w, h, { inversionAttempts: 'dontInvert' })
        if (code?.data && !doneRef.current) {
          doneRef.current = true
          onCode(code.data)
          return
        }
      }
      frame = requestAnimationFrame(tick)
    }

    navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false })
      .then((s) => {
        if (stopped) { s.getTracks().forEach(t => t.stop()); return }
        stream = s
        videoRef.current.srcObject = s
        videoRef.current.play().catch(() => {})
        frame = requestAnimationFrame(tick)
      })
      .catch(() => setCameraError('Camera not available or permission denied. You can use a handheld scanner instead.'))

    return () => {
      stopped = true
      cancelAnimationFrame(frame)
      stream?.getTracks().forEach(t => t.stop())
    }
  }, [cameraOn, onCode])

  return (
    <div className="space-y-4">
      {cameraOn && !cameraError ? (
        <div className="relative rounded-xl overflow-hidden bg-slate-900 aspect-video">
          <video ref={videoRef} className="w-full h-full object-cover" muted playsInline />
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="w-40 h-40 border-2 border-white/80 rounded-xl" />
          </div>
          <canvas ref={canvasRef} className="hidden" />
        </div>
      ) : cameraError ? (
        <p className="text-sm text-orange-700 bg-orange-50 border border-orange-200 rounded-lg px-3 py-2">{cameraError}</p>
      ) : null}
      <div className="flex justify-between items-center">
        <p className="text-xs text-slate-500">{busy ? 'Signing in…' : 'Hold the QR code on the card inside the square.'}</p>
        {!cameraError && (
          <button type="button" onClick={() => setCameraOn(c => !c)} className="btn-ghost text-xs py-1">
            {cameraOn ? <><CameraOff className="h-3.5 w-3.5" />Camera off</> : <><Camera className="h-3.5 w-3.5" />Camera on</>}
          </button>
        )}
      </div>
      <form onSubmit={e => { e.preventDefault(); if (typed.trim()) onCode(typed.trim()) }} className="flex gap-2">
        <input className="input" type="password" autoComplete="off" placeholder="Or scan with a handheld scanner…" value={typed} onChange={e => setTyped(e.target.value)} />
        <button type="submit" disabled={busy || !typed.trim()} className="btn-secondary shrink-0">Sign in</button>
      </form>
    </div>
  )
}
