// Shared controls: Tailwind's spacing scale and semantic tokens in globals.css.
export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}
const action = "rounded-action px-6 py-4 font-extrabold transition-transform disabled:cursor-not-allowed disabled:opacity-45 disabled:shadow-none disabled:hover:translate-y-0 disabled:active:translate-y-0 disabled:grayscale-[0.35]";
export const primaryButton = cx(action, "border-heavy border-ink bg-pop uppercase text-on-accent shadow-glow hover:translate-y-0.5 active:translate-y-1.5 active:shadow-none");
export const secondaryButton = cx(action, "border-heavy border-ink bg-card hover:bg-highlight");
export const outlineButton = cx(action, "border-heavy border-ink bg-card hover:bg-highlight");
const small = "rounded-action px-4 py-2 text-sm font-extrabold disabled:opacity-50";
export const smallButton = cx(small, "bg-ink text-paper");
export const smallOutlineButton = cx(small, "border-control border-ink");
const compact = "rounded-pill px-4 py-2 text-sm font-extrabold disabled:opacity-40";
export const compactButton = cx(compact, "bg-ink text-paper");
export const compactOutlineButton = cx(compact, "border-2 border-ink");
export const dangerButton = cx(compact, "bg-danger text-on-accent");
export const dangerOutlineButton = cx(compact, "border-2 border-danger/40 text-danger");
export const formInput = "form-control mt-1 bg-card px-3 py-2 text-body";
export const consumerInput = "form-control mt-2 bg-card px-4 py-3.5 text-control";
export const giftInput = "form-control bg-card px-4 py-2 font-semibold";
export const formLabel = "flex flex-col gap-1 text-sm font-semibold";
export const formNote = "text-xs font-normal text-muted";
export const panel = "rounded-card border-heavy border-ink bg-card p-5";
export const textLink = "underline underline-offset-2";
export const strongLink = cx("font-semibold", textLink);
