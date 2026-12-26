# Changelog

## 0.2.1

- `results/study-2/verify.py`: a separate script that recalculates the differences between server and shell and the counts
  of correct runs and errors from the recorded scores. Runs, tables and figures are unchanged.

## 0.2.0

- New study with its own preregistration (10.5281/zenodo.24841401): 53 tasks, six models, 2862 runs. The runs were made
  with commit `3785c7e94fbd6bbf8264b1a0a68785b078611806`.
- `results/study-2/`: tables, figures and the program that computes them again from the runs. The runs are
  in one compressed archive, stored in parts; `results/study-2/unpack.py` unpacks and checks it.
- The results of the earlier study moved from `results/` to `results/study-1/`. The files are unchanged.

## 0.1.0

- First version of the benchmark and the results of the earlier study (10.5281/zenodo.23889782).
