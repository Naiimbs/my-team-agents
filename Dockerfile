# i-vioo API + worker image. Same image, two containers:
#   API:    uvicorn ivioo.main:app --host 0.0.0.0 --port 8000
#   Worker: python -m ivioo.main worker
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml ./
COPY ivioo ./ivioo
RUN pip install . && useradd --system --uid 10001 ivioo

USER ivioo
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)" || exit 1
CMD ["uvicorn", "ivioo.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
