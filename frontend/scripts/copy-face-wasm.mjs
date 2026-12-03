// Кладёт wasm детектора лиц из node_modules в public/face/wasm, чтобы сайт отдавал его сам,
// без сторонних CDN. Модель (blaze_face_short_range.tflite) лежит в репозитории.
import { cpSync, mkdirSync } from "node:fs";

const from = "node_modules/@mediapipe/tasks-vision/wasm";
const to = "public/face/wasm";
mkdirSync(to, { recursive: true });
cpSync(from, to, { recursive: true });
