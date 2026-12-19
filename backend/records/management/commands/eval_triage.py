"""Score the AI's email sorting on the practice emails. Each run calls the AI once per email, which costs money."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.ai import FakeProvider
from records import triage
from records.triage_eval import run_once, summarise


class Command(BaseCommand):
    help = "Run the practice emails through the AI and score where it files them. Nothing is saved."

    def add_arguments(self, parser):
        parser.add_argument("--runs", type=int, default=3, help="How many times to run all emails. Default 3.")
        parser.add_argument("--json", help="Also write every outcome to this file, to compare after a change.")

    def handle(self, runs=3, json=None, **options):
        provider = triage._available_provider()
        if provider is None:
            raise CommandError("The AI isn't set up. Add OPENAI_API_KEY to backend/.env.")
        if isinstance(provider, FakeProvider):
            raise CommandError("AI_PROVIDER=fake only gives fake answers. Remove it from backend/.env to measure the AI.")
        if not 1 <= runs <= 10:
            raise CommandError("Choose between 1 and 10 runs.")
        results = []
        for number in range(1, runs + 1):
            self.stdout.write(f"\nRun {number} of {runs}")
            outcomes = run_once()
            results.append(outcomes)
            for outcome in outcomes:
                self.stdout.write(self.line(outcome))
            # Emails caught by the phishing checks don't need the AI, so they say nothing about whether it answered.
            asked = [outcome for outcome in outcomes if not outcome.reason.startswith("Looks like phishing")]
            if not any(outcome.ai_available for outcome in asked):
                raise CommandError("The AI couldn't be reached, so nothing was measured. Check the key and the network.")
        self.report(summarise(results), results)
        if json:
            self.save(json, results)

    def line(self, outcome):
        mark = "right" if outcome.correct else ("PART" if outcome.score > 0 else "WRONG")
        text = f"  {outcome.key:<4} {mark:<5}  {outcome.subject}"
        if 0 < outcome.score < 1:
            text += f" ({round(outcome.score * 100)}% of the events)"
        if outcome.long_title:
            text += f"\n         long title ({outcome.title_words} words): {outcome.got}"
        if not outcome.correct:
            text += f"\n         expected: {outcome.expected}\n         got:      {outcome.got}\n         why:      {outcome.reason}"
        return text

    def report(self, summary, results):
        runs = len(results)
        self.stdout.write(f"\nRight in every run: {sum(n == runs for n in summary['per_email'].values())} of {len(summary['per_email'])} emails")
        for key, count in summary["per_email"].items():
            if count < runs:
                self.stdout.write(f"  {key}: right in {count} of {runs} runs")
        self.stdout.write(f"Accuracy: {summary['accuracy']}% ({summary['correct']} of {summary['possible']} fully right)")
        if summary["new_event_titles"]:
            self.stdout.write(f"New event titles over 8 words: {summary['long_titles']} of {summary['new_event_titles']}")

    def save(self, path, results):
        data = [[outcome.as_dict() for outcome in run] for run in results]
        Path(path).write_text(json.dumps({"runs": data, "summary": summarise(results)}, indent=2))
        self.stdout.write(f"Saved every outcome to {path}.")
