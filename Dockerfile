FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY crivo ./crivo
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home crivo && mkdir /data && chown crivo:crivo /data
USER crivo
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["sh", "-c", "exec python -m crivo --db /data/crivo.sqlite serve --private --host 0.0.0.0 --port 8765 --public-url \"$CRIVO_PUBLIC_URL\""]
