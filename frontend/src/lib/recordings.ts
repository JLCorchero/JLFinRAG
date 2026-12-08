import type { FinRAGResponse } from "@/api/types"

type DemoRecording = {
  generated_at: string
  responses: Record<string, FinRAGResponse>
}

let recordingPromise: Promise<DemoRecording | null> | null = null

export let RECORDED_AT = ""

async function loadRecording(): Promise<DemoRecording | null> {
  if (recordingPromise === null) {
    recordingPromise = import("@/demo/responses.json")
      .then(({ default: recording }) => {
        const typedRecording = recording as unknown as DemoRecording
        RECORDED_AT = typedRecording.generated_at
        return typedRecording
      })
      .catch(() => {
        recordingPromise = null
        return null
      })
  }
  return recordingPromise
}

export async function getRecordedResponse(promptId: string): Promise<FinRAGResponse | null> {
  const recording = await loadRecording()
  return recording?.responses[promptId] ?? null
}
