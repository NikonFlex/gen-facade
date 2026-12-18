FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 'defusedxml>=0.7.1' 'ezdxf>=1.4' 'numpy>=2' 'pydantic>=2.13' 'shapely>=2.1' 'pymorphy3>=2.0' 'fastapi>=0.142' 'uvicorn>=0.54' 'pdfplumber>=0.11' httpx
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER 10001:10001
CMD ["python","-m","uvicorn","tools.orange:create","--factory","--host","127.0.0.1","--port","18015","--no-access-log"]
