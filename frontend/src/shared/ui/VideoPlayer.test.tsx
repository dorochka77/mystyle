import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { VideoPlayer } from "@/shared/ui/VideoPlayer";

it("свои кнопки вместо системных; автозапуск со звуком, без повтора, есть громкость", () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  render(<VideoPlayer src="/v.mp4" label="Пример" autoPlay />);
  const video = screen.getByLabelText("Пример") as HTMLVideoElement;
  fireEvent.canPlay(video);
  expect(video.controls).toBe(false);
  expect(video.loop).toBe(false);
  expect(video.muted).toBe(false);
  expect(play).toHaveBeenCalled();
  expect(screen.getByRole("slider", { name: "Громкость" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Выключить звук" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Смотреть: Пример" }));
  expect(play).toHaveBeenCalledTimes(2);
  play.mockRestore();
});
