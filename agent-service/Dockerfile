FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
# 国内网络：用阿里云 PyPI，避免 files.pythonhosted.org 超时
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com -r requirements.txt
COPY app ./app
COPY models ./models
COPY services ./services
COPY prompts ./prompts
COPY rubric ./rubric
ENV PYTHONPATH=/app
EXPOSE 8090
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8090"]
