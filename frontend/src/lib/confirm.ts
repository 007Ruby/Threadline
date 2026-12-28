/** Something the server noticed before saving. key names it, so saying yes to one never says yes to another. */
export interface Question { key: string; text: string; reason: boolean }
/** The reason given (empty when none was needed), or null to go back. */
type Ask = (questions: Question[]) => Promise<string | null>;

let ask: Ask | null = null;

/** The app's one confirmation box registers itself here, so any request can use it. */
export function onConfirm(show: Ask | null) {
  ask = show;
}

/** Put the questions to the person. With no box on the page, nothing is agreed to. */
export const putToPerson: Ask = (questions) => (ask ? ask(questions) : Promise.resolve(null));
