"use client";

import React, { useEffect, useRef, useState } from "react";
import { Camera, CameraOff } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui";

const SCAN_EVERY_MS = 200;
const SAME_CODE_PAUSE_MS = 4000; // a ticket held in front of the lens is read once
const DECODE_WIDTH = 640;

type Decode = (canvas: HTMLCanvasElement) => Promise<string | null>;

/** The phone's own QR reader when it has one (Android); otherwise a small decoder (iPhone, desktop). */
async function makeDecoder(): Promise<Decode> {
  const Native = (window as any).BarcodeDetector;
  const formats: string[] = Native ? await Native.getSupportedFormats().catch(() => []) : [];
  if (formats.includes("qr_code")) {
    const detector = new Native({ formats: ["qr_code"] });
    return async (canvas) => (await detector.detect(canvas))[0]?.rawValue || null;
  }
  const { default: jsQR } = await import("jsqr");
  return async (canvas) => {
    const image = canvas.getContext("2d", { willReadFrequently: true })!.getImageData(0, 0, canvas.width, canvas.height);
    return jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" })?.data || null;
  };
}

const problemText = (err: any): string =>
  err?.name === "NotAllowedError"
    ? "The camera is blocked. Allow it for this site in the browser settings."
    : err?.name === "NotFoundError"
      ? "This device has no camera."
      : "The camera could not start. Close other apps that use it and try again.";

/** Reads ticket QR codes with the phone camera. Frames stay on the device. */
export function CameraScanner({ onScan, paused }: { onScan: (code: string) => void; paused: boolean }) {
  const { tr } = useAuth();
  const [on, setOn] = useState(false);
  const [problem, setProblem] = useState("");
  const videoRef = useRef<HTMLVideoElement>(null);
  const latest = useRef({ onScan, paused });
  latest.current = { onScan, paused };

  useEffect(() => {
    if (!on) return;
    let stopped = false;
    let stream: MediaStream | null = null;
    let timer = 0;
    let last = { code: "", at: 0 };

    const run = async () => {
      // Browsers open the camera only on a secure (https) page or on this computer itself
      if (!navigator.mediaDevices?.getUserMedia) {
        setProblem("The camera works only over a secure (https) address.");
        setOn(false);
        return;
      }
      try {
        const [media, decode] = await Promise.all([
          navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false }),
          makeDecoder(),
        ]);
        stream = media;
        const video = videoRef.current;
        if (stopped || !video) {
          media.getTracks().forEach((t) => t.stop());
          return;
        }
        video.srcObject = media;
        await video.play();
        const canvas = document.createElement("canvas");
        const look = async () => {
          if (stopped) return;
          if (!latest.current.paused && video.videoWidth) {
            canvas.width = DECODE_WIDTH;
            canvas.height = Math.round((DECODE_WIDTH * video.videoHeight) / video.videoWidth);
            canvas.getContext("2d", { willReadFrequently: true })!.drawImage(video, 0, 0, canvas.width, canvas.height);
            const code = await decode(canvas).catch(() => null);
            if (code && !stopped && (code !== last.code || Date.now() - last.at > SAME_CODE_PAUSE_MS)) {
              last = { code, at: Date.now() };
              navigator.vibrate?.(80);
              latest.current.onScan(code);
            } else if (code) {
              last.at = Date.now();
            }
          }
          timer = window.setTimeout(look, SCAN_EVERY_MS);
        };
        look();
      } catch (err) {
        if (stopped) return;
        setProblem(problemText(err));
        setOn(false);
      }
    };
    run();

    return () => {
      stopped = true;
      window.clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [on]);

  return (
    <div className="space-y-3">
      <Button
        type="button"
        size="lg"
        variant={on ? "outline" : "primary"}
        className="w-full"
        onClick={() => {
          setProblem("");
          setOn((v) => !v);
        }}
      >
        {on ? <CameraOff className="h-5 w-5" /> : <Camera className="h-5 w-5" />}
        {on ? tr("Stop Camera") : tr("Scan with Camera")}
      </Button>
      {problem && (
        <p role="alert" className="khmer-safe rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs font-medium text-danger">
          {tr(problem)}
        </p>
      )}
      {on && (
        <div className="relative overflow-hidden rounded-2xl border border-border bg-black">
          <video ref={videoRef} playsInline muted className="aspect-square w-full object-cover" />
          <div className="pointer-events-none absolute inset-[18%] rounded-2xl border-4 border-white/80" />
          <p className="khmer-safe absolute inset-x-0 bottom-0 bg-black/60 px-3 py-2 text-center text-xs font-semibold text-white">
            {paused ? tr("Checking...") : tr("Hold the ticket QR code inside the frame")}
          </p>
        </div>
      )}
    </div>
  );
}
