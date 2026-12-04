/**
 * What the text calls this machine: "Deck" on a Steam Deck, "PC" elsewhere.
 *
 * "this Deck" on a desktop reads as a bug. The backend is asked once at start
 * (index.tsx); "Deck" until it answers, which on a Deck is already right. Text
 * about the Deck's own hardware (its gyro, its controller) keeps the word.
 *
 * Imports nothing, so text modules can use it and still be tested alone.
 */
let word: "Deck" | "PC" = "Deck";

export function device(): string {
  return word;
}

export function setDevice(answer: string): void {
  if (answer === "PC" || answer === "Deck") word = answer;
}
