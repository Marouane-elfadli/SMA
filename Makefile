export PYTHONPATH=src
test:        ; python -m pytest tests -q
live:        ; python experiments/run_live_validation.py --n 30 --seeds 3
experiments: ; python experiments/run_experiments.py && python experiments/run_experiments_learning.py
figures:     ; python experiments/make_figures.py && python experiments/make_tables_final.py
paper:       ; cd paper_final && pdflatex main && bibtex main && pdflatex main && pdflatex main
