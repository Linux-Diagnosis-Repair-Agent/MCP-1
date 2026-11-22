FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir 'pydantic>=2,<3' 'python-dotenv>=1,<2'
COPY McpServer/src /app/McpServer/src
COPY WebServer/sysadmin-copilot/web /app/WebServer/sysadmin-copilot/web
COPY TestDashboard /app/TestDashboard
RUN mkdir -p /reports /tmp/copilot-audit && chown -R 10001:10001 /reports /tmp/copilot-audit
ENV REPORT_DIR=/reports AUDIT_DIR=/tmp/copilot-audit PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8080
CMD ["python", "/app/TestDashboard/server.py"]
