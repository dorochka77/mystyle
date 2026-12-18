import { afterEach, expect, it, vi } from "vitest";
import { readPicked, uploadPhoto, UPLOAD_FAILED } from "@/features/order/photos";

const form = { upload_id: "u1", url: "https://s3.test/stylist", fields: { key: "uploads/u1" } };
const checked = { id: "u1", status: "checked", width: 800, height: 1000, face: null, crop: null };
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const file = new File(["jpeg"], "me.jpg", { type: "image/jpeg" });
const fast = { retryDelaysMs: [0, 0], attemptTimeoutMs: 1000 };

function server(s3: () => Promise<Response>) {
  const calls: string[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    if (url === "/api/photos/uploads") return json(201, form);
    if (url === form.url) return s3();
    if (url === "/api/photos/uploads/u1/file") return json(201, { upload_id: "u1" });
    if (url === "/api/photos") return json(201, checked);
    throw new Error(url);
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

it("повторяет отправку в хранилище при обрыве сети и не трогает запасной путь", async () => {
  let n = 0;
  const calls = server(async () => {
    n += 1;
    if (n < 3) throw new TypeError("Load failed");
    return new Response(null, { status: 204 });
  });
  const r = await uploadPhoto(file, fast);
  expect(r.ok).toBe(true);
  expect(calls.filter((c) => c.includes("s3.test"))).toHaveLength(3);
  expect(calls).not.toContain("POST /api/photos/uploads/u1/file");
});

it("после трёх обрывов шлёт файл через наш API и идёт дальше обычным путём", async () => {
  const calls = server(async () => {
    throw new TypeError("Load failed");
  });
  const r = await uploadPhoto(file, fast);
  expect(r).toEqual({ ok: true, photo: checked });
  expect(calls).toEqual([
    "POST /api/photos/uploads",
    "POST https://s3.test/stylist",
    "POST https://s3.test/stylist",
    "POST https://s3.test/stylist",
    "POST /api/photos/uploads/u1/file",
    "POST /api/photos",
  ]);
});

it("понятный текст, если не дошёл ни один путь", async () => {
  server(async () => {
    throw new TypeError("Load failed");
  });
  const original = globalThis.fetch;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) =>
    url === "/api/photos/uploads/u1/file" ? Promise.reject(new TypeError("Load failed")) : original(url, init),
  );
  const r = await uploadPhoto(file, fast);
  expect(r).toEqual({ ok: false, message: UPLOAD_FAILED });
});

it("читает выбранный файл в память", async () => {
  const r = await readPicked([file]);
  expect(r.ok).toBe(true);
  if (r.ok) {
    expect(r.files[0]).not.toBe(file);
    expect(await r.files[0]!.text()).toBe("jpeg");
  }
});

it("старт загрузки и регистрация фото переживают обрыв связи", async () => {
  const calls: string[] = [];
  const failed = new Set<string>();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      // Каждый путь API первый раз обрывается, второй раз отвечает.
      if (!failed.has(url) && url.startsWith("/api/")) {
        failed.add(url);
        throw new TypeError("Load failed");
      }
      if (url === "/api/photos/uploads") return json(201, form);
      if (url === form.url) return new Response(null, { status: 204 });
      if (url === "/api/photos") return json(202, { ...checked, status: "processing" });
      if (url === "/api/photos/u1") return json(200, checked);
      throw new Error(url);
    }),
  );
  const r = await uploadPhoto(file, { ...fast, apiRetryMs: [0, 0] });
  expect(r).toEqual({ ok: true, photo: checked });
  expect(calls.filter((c) => c === "POST /api/photos/uploads")).toHaveLength(2);
  expect(calls.filter((c) => c === "POST /api/photos")).toHaveLength(2);
  // Обрыв во время опроса готовности тоже не ломает загрузку.
  expect(calls.filter((c) => c === "GET /api/photos/u1")).toHaveLength(2);
});

it("при перегрузке (429) повторяет дважды и честно сдаётся", async () => {
  let starts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/photos/uploads") {
        starts += 1;
        return json(429, { error: { code: "rate_limited" } });
      }
      throw new Error(url);
    }),
  );
  const r = await uploadPhoto(file, { ...fast, apiRetryMs: [0, 0] });
  expect(r.ok).toBe(false);
  expect(starts).toBe(3);
});

it("отказ с кодом 4xx не повторяет", async () => {
  let starts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/photos/uploads") {
        starts += 1;
        return json(403, { error: { code: "forbidden" } });
      }
      throw new Error(url);
    }),
  );
  const r = await uploadPhoto(file, { ...fast, apiRetryMs: [0, 0] });
  expect(r.ok).toBe(false);
  expect(starts).toBe(1);
});


it("при падении прямой загрузки крупного файла шлёт его по частям строго последовательно и повторяет только упавший фрагмент", async () => {
  const big = new File([new Uint8Array(10)], "big.jpg", { type: "image/jpeg" });
  const calls: string[] = [];
  let inFlight = 0;
  let maxInFlight = 0;
  let chunk1Fails = 0;

  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      inFlight += 1;
      maxInFlight = Math.max(maxInFlight, inFlight);
      calls.push(`${init?.method ?? "GET"} ${url}`);
      try {
        await Promise.resolve();
        if (url === "/api/photos/uploads") return json(201, form);
        if (url === form.url) throw new TypeError("Load failed");
        if (url === "/api/photos/uploads/u1/chunks/1" && chunk1Fails === 0) {
          chunk1Fails += 1;
          throw new TypeError("Load failed");
        }
        if (url.startsWith("/api/photos/uploads/u1/chunks/complete")) return json(201, { upload_id: "u1" });
        if (url.startsWith("/api/photos/uploads/u1/chunks/")) {
          const idx = Number(url.split("/").pop());
          return json(201, { upload_id: "u1", chunk_index: idx, total_chunks: 3 });
        }
        if (url === "/api/photos") return json(201, checked);
        throw new Error(url);
      } finally {
        inFlight -= 1;
      }
    }),
  );

  const r = await uploadPhoto(big, {
    ...fast,
    chunkSizeBytes: 4,
    chunkRetryDelaysMs: [0, 0],
    chunkTimeoutMs: 1000,
    apiRetryMs: [0, 0],
  });
  expect(r).toEqual({ ok: true, photo: checked });
  expect(maxInFlight).toBe(1);
  // chunk 0 — 1 раз, chunk 1 — 2 раза (повтор), chunk 2 — 1 раз, затем complete
  expect(calls.filter((c) => c === "POST /api/photos/uploads/u1/chunks/0")).toHaveLength(1);
  expect(calls.filter((c) => c === "POST /api/photos/uploads/u1/chunks/1")).toHaveLength(2);
  expect(calls.filter((c) => c === "POST /api/photos/uploads/u1/chunks/2")).toHaveLength(1);
  expect(calls.filter((c) => c === "POST /api/photos/uploads/u1/chunks/complete")).toHaveLength(1);
  expect(calls).not.toContain("POST /api/photos/uploads/u1/file");
});
