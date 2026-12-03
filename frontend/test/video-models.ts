import type { VideoModels } from "@/features/admin/admin";

/** Пример каталога для тестов, не данные о реальном провайдере. */
export const VIDEO_MODELS: VideoModels = {
  provider: "mock",
  models: [
    {
      id: "test/video",
      name: "Тестовая модель",
      kind: "video",
      description: "",
      durations: Array.from({ length: 13 }, (_, i) => i + 3),
      resolutions: ["360p", "720p", "1080p"],
      aspect_ratios: ["9:16"],
      frame_types: ["first_frame", "last_frame"],
      supports_text: true,
      supports_references: false,
      supports_video_input: false,
      supports_audio_input: false,
      frames_exclusive_with_references: false,
      video_input_billed: false,
      generates_audio: true,
      silenceable: true,
      supported_parameters: [],
      price_rows: [{ unit: "second", variant: null, resolution: "720p", price: 3 }],
    },
  ],
};
