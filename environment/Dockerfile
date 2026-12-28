FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8 TZ=UTC
WORKDIR /app
COPY starter/ /app/
RUN chmod +x /app/smoke.py 2>/dev/null || true
CMD ["python3", "-c", "print('curriculum-pathway workspace ready')"]
