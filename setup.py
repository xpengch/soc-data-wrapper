"""Setup configuration for SoC Data Cleaning Tool."""

from setuptools import setup, find_packages
from pathlib import Path


# 读取README
readme_file = Path(__file__).parent / "README.md"
long_description = readme_file.read_text(encoding="utf-8") if readme_file.exists() else ""

# 读取requirements
requirements_file = Path(__file__).parent / "requirements.txt"
requirements = []
if requirements_file.exists():
    requirements = [
        line.strip()
        for line in requirements_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]

setup(
    name="soc-data-wrapper",
    version="1.0.0",
    author="SoC Data Team",
    author_email="soc@example.com",
    description="SoC芯片数据清理工具 - 解析、抽取、向量化SoC文档",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/your-org/soc-data-wrapper",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    package_data={
        "": ["*.yaml", "*.yml", "*.sql", "*.cql"],
    },
    include_package_data=True,
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Text Processing :: Linguistic",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.10",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=8.3.4",
            "pytest-cov>=6.0.0",
            "black>=24.10.0",
            "flake8>=7.1.1",
        ],
    },
    entry_points={
        "console_scripts": [
            "soc-data=sdk.client:main",
        ],
    },
    keywords="soc chip document-processing entity-extraction vector-database knowledge-graph",
    project_urls={
        "Bug Reports": "https://github.com/your-org/soc-data-wrapper/issues",
        "Source": "https://github.com/your-org/soc-data-wrapper",
        "Documentation": "https://github.com/your-org/soc-data-wrapper/wiki",
    },
)
