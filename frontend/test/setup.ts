import "@testing-library/jest-dom/vitest";

// Детектор лиц (MediaPipe, wasm) в jsdom не работает: по умолчанию «лицо в порядке».
vi.mock("@/features/order/face", async (original) => ({
  ...(await original<typeof import("@/features/order/face")>()),
  checkFace: vi.fn(async () => "ok"),
}));
