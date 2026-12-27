import type { VariationDetails } from "../../api/types";

/** "AED 310,000 and 9 days", or whichever of the two is recorded. Empty when neither is. */
export function changeFigures(money: (value: number) => string, amount: number | null, days: number | null) {
  const parts = amount === null ? [] : [money(amount)];
  if (days !== null) parts.push(days === 0 ? "no extra time" : days === 1 ? "1 day" : `${days} days`);
  return parts.join(" and ");
}

/** What you asked for and what the Engineer agreed, in a sentence each. Empty before there's either. */
export function changeSentence({ asked, answer, agreed }: VariationDetails, money: (value: number) => string) {
  const wanted = changeFigures(money, asked.amount, asked.days);
  const given = changeFigures(money, agreed.amount, agreed.days);
  const said = wanted ? [`You asked for ${wanted}.`] : [];
  if (answer === "not_variation") said.push("The Engineer says it isn't a variation.");
  else if (answer === "cancelled") said.push("The change isn't going ahead.");
  else if (answer) said.push(given ? `The Engineer agreed ${given}.` : answer === "agreed" ? "The Engineer agreed." : "The Engineer didn't agree any of it.");
  return said.join(" ");
}
