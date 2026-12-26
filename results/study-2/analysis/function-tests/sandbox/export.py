"""The table of the repository from the last step: verdicts.csv in the working folder, without paths of the machine."""
import csv, re
from common import WORK
COLUMNS = {"run": "run_id", "task": "task_id", "function": "function", "version": "version", "kind": "kind",
           "rests_on": "rests_on", "verdict": "verdict", "raw_verdict": "raw_verdict",
           "share_of_matching_energies": "share_of_matching_energies", "detail": "detail",
           "checked_by_hand": "checked_by_hand"}

def clean(text):
    return re.sub(r"\s*\(?/(Users|private|tmp|home|var)\S*.*$", "", text).replace("10 Dq", "10Dq")

if __name__ == "__main__":
    with open(WORK / "tests_functions.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    with open(WORK / "verdicts.csv", "w", newline="", encoding="utf-8") as fh:
        out = csv.writer(fh, lineterminator="\n")
        out.writerow(COLUMNS.values())
        out.writerows([clean(r[k]) if k in ("detail", "verdict", "raw_verdict") else r[k] for k in COLUMNS] for r in rows)
