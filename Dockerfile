FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY colmeia ./colmeia
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home colmeia && mkdir /data && chown colmeia:colmeia /data
USER colmeia
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["sh", "-c", "exec python -m colmeia --db /data/colmeia.sqlite serve --private --host 0.0.0.0 --port 8765 --public-url \"$COLMEIA_PUBLIC_URL\""]
