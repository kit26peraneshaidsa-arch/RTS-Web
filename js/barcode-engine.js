/**
 * Pure Vanilla JS Code 128B Barcode Encoder & Native BarcodeDetector Scanner
 * Zero external libraries.
 */

// ISO/IEC 15417 Code 128 width patterns (values 0..106)
const CODE128_PATTERNS = [
  "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
  "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
  "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
  "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
  "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
  "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
  "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
  "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
  "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
  "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
  "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
  "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
  "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
  "211214", "211232", "2331112"
];

const START_B = 104;
const STOP_CODE = 106;

/**
 * Encodes a string into Code 128B module widths.
 */
export function encodeCode128B(text) {
  const sanitized = String(text || "TNPDS-0000").replace(/[^\x20-\x7E]/g, "-");
  const values = [START_B];
  let checksum = START_B;

  for (let i = 0; i < sanitized.length; i += 1) {
    const codeVal = sanitized.charCodeAt(i) - 32;
    values.push(codeVal);
    checksum += codeVal * (i + 1);
  }

  values.push(checksum % 103);
  values.push(STOP_CODE);

  const widths = [];
  for (const val of values) {
    const pattern = CODE128_PATTERNS[val];
    for (let j = 0; j < pattern.length; j += 1) {
      widths.push(Number(pattern[j]));
    }
  }
  return { text: sanitized, widths };
}

/**
 * Renders a crisp, scannable Code 128B barcode onto the target <canvas>.
 */
export function renderCode128Barcode(canvas, text) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const { text: label, widths } = encodeCode128B(text);
  const totalModules = widths.reduce((sum, w) => sum + w, 0);
  const quietModules = 10;
  const modulePx = 2.4;
  const barHeight = 84;
  const topPad = 14;
  const bottomTextPad = 28;

  const width = Math.ceil((totalModules + quietModules * 2) * modulePx);
  const height = topPad + barHeight + bottomTextPad;

  canvas.width = width;
  canvas.height = height;

  // Solid pure white background for scanner contrast
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, width, height);

  // Draw alternating bars & spaces
  let x = quietModules * modulePx;
  ctx.fillStyle = "#000000";
  for (let i = 0; i < widths.length; i += 1) {
    const wPx = widths[i] * modulePx;
    if (i % 2 === 0) {
      ctx.fillRect(Math.round(x), topPad, Math.max(1, Math.round(wPx)), barHeight);
    }
    x += wPx;
  }

  // Human-readable Ticket ID beneath bars
  ctx.fillStyle = "#150202";
  ctx.font = "bold 14px monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(label, width / 2, topPad + barHeight + 15);
}

export function downloadBarcodePng(canvas, ticketId) {
  if (!canvas) return;
  const link = document.createElement("a");
  link.download = `ticket-${ticketId}.png`;
  link.href = canvas.toDataURL("image/png");
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export function isBarcodeDetectorAvailable() {
  return typeof window !== "undefined" && "BarcodeDetector" in window;
}

export class StaffScannerController {
  constructor() {
    this.stream = null;
    this.rafId = null;
    this.detector = null;
    this.running = false;
  }

  async startCamera(videoEl, onDetected, onStatus) {
    this.stop();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      onStatus("camera_unavailable");
      return false;
    }

    if (!isBarcodeDetectorAvailable()) {
      onStatus("detector_unavailable");
      return false;
    }

    try {
      this.detector = new window.BarcodeDetector({
        formats: ["code_128", "qr_code", "ean_13", "code_39"]
      });
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
        audio: false
      });
      videoEl.srcObject = this.stream;
      await videoEl.play();
      this.running = true;
      onStatus("scanning");

      const scanFrame = async () => {
        if (!this.running) return;
        try {
          if (videoEl.readyState >= 2) {
            const barcodes = await this.detector.detect(videoEl);
            if (barcodes && barcodes.length > 0 && barcodes[0].rawValue) {
              const value = barcodes[0].rawValue.trim();
              this.stop();
              onDetected(value, "camera_barcode_detector");
              return;
            }
          }
        } catch {
          // Ignore transient frame decode errors
        }
        this.rafId = window.requestAnimationFrame(scanFrame);
      };
      this.rafId = window.requestAnimationFrame(scanFrame);
      return true;
    } catch {
      this.stop();
      onStatus("camera_denied");
      return false;
    }
  }

  async scanImageFile(file) {
    if (!file) return { ok: false, reason: "no_file" };

    if (isBarcodeDetectorAvailable() && typeof createImageBitmap === "function") {
      try {
        const bitmap = await createImageBitmap(file);
        const detector = new window.BarcodeDetector({
          formats: ["code_128", "qr_code", "ean_13", "code_39"]
        });
        const found = await detector.detect(bitmap);
        if (found && found.length > 0 && found[0].rawValue) {
          return { ok: true, value: found[0].rawValue.trim(), method: "image_barcode_detector" };
        }
      } catch {
        // Fall through to filename inspection
      }
    }

    // Zero-library fallback: extract Ticket ID from downloaded PNG filename (e.g. ticket-FPS-123456.png)
    const match = file.name.match(/(RSTS-[A-Z0-9-]+|FPS-[A-Z0-9-]+)/i);
    if (match) {
      return { ok: true, value: match[1].toUpperCase(), method: "filename_fallback" };
    }

    return { ok: false, reason: "not_detected" };
  }

  stop() {
    this.running = false;
    if (this.rafId !== null) {
      window.cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        track.stop();
      }
      this.stream = null;
    }
  }
}
