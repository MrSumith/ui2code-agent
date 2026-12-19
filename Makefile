.PHONY: install doctor test smoke dev lean full estimate app report docker
install:
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && playwright install chromium
doctor:        ## check setup (add --api for one tiny paid call)
	python -m src.doctor
test:
	python -m pytest
estimate:      ## cost estimate for the lean subset, spends nothing
	python -m eval.run_benchmark --subset lean --dry-run
smoke:         ## 3 mockups on the cheap model (~ cents)
	python -m eval.run_benchmark --run-name smoke --subset smoke --model claude-haiku-5-5 --judge-model claude-haiku-5-5
dev:           ## 12 mockups on the cheap model
	python -m eval.run_benchmark --run-name dev --subset dev --model claude-haiku-5-5 --judge-model claude-haiku-5-5
lean:          ## 24 mockups on the default model: the "real" run
	python -m eval.run_benchmark --run-name final --subset lean --max-cost-usd 10
	python -m eval.run_benchmark --run-name final --subset lean --mode agent_ssim --max-cost-usd 10
report:
	python -m eval.analyze --runs final
app:
	streamlit run app.py
docker:
	docker build -t ui2code-agent . && docker run --rm -p 8501:8501 --env-file .env ui2code-agent
