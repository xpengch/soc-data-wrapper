.PHONY: help install test clean run-db stop-db status init-db reset-db process

# 默认目标
help:
	@echo "SoC Data Cleaning Tool - 常用命令"
	@echo ""
	@echo "安装与设置:"
	@echo "  make install      - 安装依赖"
	@echo "  make dev-install  - 安装开发依赖"
	@echo ""
	@echo "数据库操作:"
	@echo "  make run-db       - 启动数据库 (docker)"
	@echo "  make stop-db      - 停止数据库"
	@echo "  make status       - 查看数据库状态"
	@echo "  make init-db      - 初始化数据库"
	@echo "  make reset-db     - 重置数据库 (清空所有数据)"
	@echo ""
	@echo "文档处理:"
	@echo "  make process      - 处理示例文档 (DRY RUN)"
	@echo "  make process-live - 处理示例文档 (写入数据库)"
	@echo ""
	@echo "测试与检查:"
	@echo "  make test         - 运行测试"
	@echo "  make lint         - 代码检查"
	@echo "  make format       - 代码格式化"
	@echo ""
	@echo "其他:"
	@echo "  make clean        - 清理临时文件"
	@echo "  make help         - 显示此帮助"

# 安装
install:
	pip install -r requirements.txt

dev-install:
	pip install -r requirements.txt
	pip install -e ".[dev]"

# 数据库操作
run-db:
	docker-compose up -d
	@echo "等待数据库启动..."
	@sleep 5
	@echo "数据库已启动"

stop-db:
	docker-compose down

status:
	docker-compose ps
	@echo ""
	@python -m src.cli status

init-db:
	@echo "初始化PostgreSQL数据库..."
	@echo "请运行: python -m src.cli init-pg -w <password>"

reset-db:
	@echo "警告: 这将删除所有数据!"
	@python -m src.cli truncate -y

# 文档处理
process:
	@echo "处理示例文档 (DRY RUN)..."
	@python -m src.cli process examples/register_description.md

process-live:
	@echo "处理示例文档 (写入数据库)..."
	@python -m src.cli process examples/register_description.md --no-dry-run

# 测试
test:
	pytest tests/ -v

test-coverage:
	pytest tests/ -v --cov=src --cov-report=html

# 代码检查
lint:
	flake8 src/ tests/

format:
	black src/ tests/

# 清理
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.coverage" -delete
	rm -rf .pytest_cache
	rm -rf htmlcov
	rm -rf .coverage
