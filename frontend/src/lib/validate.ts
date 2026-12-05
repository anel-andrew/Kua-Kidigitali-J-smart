// Form checks that run in the browser before anything is sent, so a missing or wrong field is
// marked in place with how to fix it. The API still validates everything again.
import type { Dispatch, FormEvent, SetStateAction } from "react";
import { tr } from "./i18n";

type Problem = string | undefined;

export const required = (value: string): Problem =>
  value.trim() ? undefined : tr("Jaza sehemu hii.", "Fill in this field.");

export const email = (value: string): Problem =>
  !value.trim() || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim())
    ? undefined
    : tr("Andika barua pepe kamili, mfano jina@mfano.com.", "Enter a full email address, like name@example.com.");

export const minLength = (value: string, length: number): Problem =>
  !value || value.length >= length
    ? undefined
    : tr(
        `Andika herufi ${length} au zaidi (sasa ni ${value.length}).`,
        `Use at least ${length} characters (you have ${value.length}).`,
      );

export const httpsUrl = (value: string): Problem =>
  !value.trim() || /^https:\/\/[^\s.]+\.\S+$/.test(value.trim())
    ? undefined
    : tr("Kiungo kianze na https://, mfano https://www.canva.com.", "The link must start with https://, like https://www.canva.com.");

export const atLeast = (value: string, minimum: number, unit = ""): Problem =>
  value === "" || Number(value) >= minimum
    ? undefined
    : tr(`Weka ${unit}${minimum.toLocaleString("en-US")} au zaidi.`, `Enter ${unit}${minimum.toLocaleString("en-US")} or more.`);

/** The first problem found for each field, keyed by field name. Empty when the form is valid. */
export function problems(checks: Record<string, Problem[]>): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [field, results] of Object.entries(checks)) {
    const first = results.find(Boolean);
    if (first) found[field] = first;
  }
  return found;
}

/** Moves the keyboard to the first field marked invalid, once React has drawn the marks. */
export function focusFirstInvalid(form: EventTarget | null) {
  setTimeout(() => (form as HTMLFormElement | null)?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
}

/** Put on a form's onInput: editing a field (marked with data-field) clears that field's error. */
export function clearOnInput(setErrors: Dispatch<SetStateAction<Record<string, string>>>) {
  return (event: FormEvent<HTMLFormElement>) => {
    const field = (event.target as HTMLElement).dataset?.field;
    if (field) setErrors((current) => (field in current ? Object.fromEntries(Object.entries(current).filter(([k]) => k !== field)) : current));
  };
}
