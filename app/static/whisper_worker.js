import { pipeline, env } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.1.2";

env.allowLocalModels = false;
if (env.backends?.onnx?.wasm) {
  env.backends.onnx.wasm.numThreads = 1;
}

let transcriberPromise = null;

async function getTranscriber() {
  if (!transcriberPromise) {
    transcriberPromise = pipeline("automatic-speech-recognition", "Xenova/whisper-tiny", {
      dtype: "q8",
      progress_callback: (info) => {
        if (info.status === "progress" && typeof info.progress === "number") {
          self.postMessage({ type: "progress", progress: Math.round(info.progress) });
        }
      },
    });
  }
  return transcriberPromise;
}

self.onmessage = async (event) => {
  const { audio } = event.data || {};
  if (!audio) return;
  try {
    self.postMessage({ type: "status", message: "جاري تحميل محرك الصوت العربي (أول مرة فقط)..." });
    const transcriber = await getTranscriber();
    self.postMessage({ type: "status", message: "جاري تحويل الصوت إلى نص..." });
    const result = await transcriber(audio, { language: "arabic", task: "transcribe" });
    self.postMessage({ type: "result", text: (result?.text || "").trim() });
  } catch (err) {
    transcriberPromise = null;
    self.postMessage({ type: "error", message: err?.message || String(err) });
  }
};
