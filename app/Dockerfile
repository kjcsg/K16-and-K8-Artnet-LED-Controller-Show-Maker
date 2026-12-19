# LED Show Maker. Build from the repository root: docker build -f app/Dockerfile .
FROM python:3.12-slim
RUN pip install --no-cache-dir numpy==2.* pycryptodome==3.* fastapi==0.115.* uvicorn==0.32.* pillow==12.* av==16.*
COPY k16tool /opt/k16/k16tool
COPY app /opt/k16/app
WORKDIR /opt/k16/app
RUN mkdir -p /data && chown 1000:1000 /data
ENV DATA=/data PYTHONDONTWRITEBYTECODE=1
VOLUME /data
USER 1000:1000
EXPOSE 8000
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
