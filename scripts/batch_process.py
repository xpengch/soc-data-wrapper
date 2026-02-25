"""批量处理脚本

用于批量处理文档的便捷脚本。
"""

import os
import sys
import argparse
import yaml
from pathlib import Path
from datetime import datetime

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.main import ProcessingPipeline
from src.utils import setup_logging, ensure_dir, format_time


def main():
    parser = argparse.ArgumentParser(
        description="批量处理SoC文档",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 处理单个文件
  python batch_process.py document.docx

  # 处理整个目录
  python batch_process.py ./docs/ --output results.json

  # 使用指定配置
  python batch_process.py ./docs/ --config my_config.yaml

  # 实际写入数据库（关闭dry-run）
  python batch_process.py ./docs/ --no-dry-run

  # 只处理特定类型文件
  python batch_process.py ./docs/ --pattern "*.docx"
        """
    )

    parser.add_argument(
        'paths',
        nargs='+',
        help='要处理的文件或目录路径'
    )

    parser.add_argument(
        '--config', '-c',
        default='config/config.yaml',
        help='配置文件路径'
    )

    parser.add_argument(
        '--output', '-o',
        help='输出结果到JSON文件'
    )

    parser.add_argument(
        '--pattern', '-p',
        default="**/*.{docx,pptx,md,txt}",
        help='文件匹配模式'
    )

    parser.add_argument(
        '--no-dry-run',
        action='store_true',
        help='关闭dry-run模式，实际写入数据库'
    )

    parser.add_argument(
        '--recursive', '-r',
        action='store_true',
        default=True,
        help='递归处理子目录'
    )

    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='日志级别'
    )

    parser.add_argument(
        '--log-file',
        help='日志文件路径'
    )

    args = parser.parse_args()

    # 设置日志
    logger = setup_logging(
        log_level=args.log_level,
        log_file=args.log_file
    )

    # 加载配置
    config_path = Path(args.config)
    if not config_path.exists():
        logger.error(f"配置文件不存在: {args.config}")
        return 1

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 覆盖dry-run设置
    if not args.no_dry_run:
        config['etl']['dry_run'] = True
        logger.info("DRY RUN模式: 不会实际写入数据库")
    else:
        config['etl']['dry_run'] = False
        logger.info("LIVE模式: 将写入数据库")

    # 创建处理管道
    pipeline = ProcessingPipeline(config)

    try:
        start_time = datetime.now()
        logger.info(f"开始处理 {len(args.paths)} 个路径")

        # 处理每个路径
        all_results = []
        total_files = 0

        for path_str in args.paths:
            path = Path(path_str)

            if not path.exists():
                logger.warning(f"路径不存在: {path_str}")
                continue

            if path.is_file():
                # 处理单个文件
                logger.info(f"处理文件: {path}")
                result = pipeline.process_document(str(path))
                all_results.append(result)
                total_files += 1

                if result.success:
                    logger.info(
                        f"  成功: {result.chunks_count} 块, "
                        f"{result.entities_count} 实体, "
                        f"{result.relations_count} 关系"
                    )
                else:
                    logger.error(f"  失败: {result.errors}")

            elif path.is_dir():
                # 处理目录
                logger.info(f"处理目录: {path}")

                # 收集文件
                if args.recursive:
                    files = list(path.rglob(args.pattern.replace("**/", "")))
                else:
                    files = list(path.glob(args.pattern))

                files = [f for f in files if f.is_file()]
                logger.info(f"  找到 {len(files)} 个文件")

                for file_path in files:
                    logger.info(f"  处理: {file_path.name}")
                    result = pipeline.process_document(str(file_path))
                    all_results.append(result)
                    total_files += 1

        # 生成汇总
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        success_count = sum(1 for r in all_results if r.success)
        failed_count = total_files - success_count
        total_chunks = sum(r.chunks_count for r in all_results)
        total_entities = sum(r.entities_count for r in all_results)
        total_relations = sum(r.relations_count for r in all_results)

        summary = {
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'duration_seconds': duration,
            'total_files': total_files,
            'success_count': success_count,
            'failed_count': failed_count,
            'total_chunks': total_chunks,
            'total_entities': total_entities,
            'total_relations': total_relations,
            'dry_run': config['etl']['dry_run'],
            'results': [
                {
                    'source': r.source,
                    'success': r.success,
                    'chunks_count': r.chunks_count,
                    'entities_count': r.entities_count,
                    'relations_count': r.relations_count,
                    'errors': r.errors,
                }
                for r in all_results
            ]
        }

        # 打印汇总
        logger.info("\n" + "=" * 60)
        logger.info("处理汇总:")
        logger.info(f"  总文件数: {total_files}")
        logger.info(f"  成功: {success_count}")
        logger.info(f"  失败: {failed_count}")
        logger.info(f"  总块数: {total_chunks}")
        logger.info(f"  总实体数: {total_entities}")
        logger.info(f"  总关系数: {total_relations}")
        logger.info(f"  处理时间: {format_time(duration)}")
        logger.info(f"  模式: {'DRY RUN' if config['etl']['dry_run'] else 'LIVE'}")
        logger.info("=" * 60)

        # 输出结果到文件
        if args.output:
            output_path = Path(args.output)
            ensure_dir(output_path.parent)

            with open(output_path, 'w', encoding='utf-8') as f:
                yaml.dump(summary, f, allow_unicode=True, default_flow_style=False)

            logger.info(f"\n结果已保存到: {args.output}")

        return 0 if failed_count == 0 else 1

    except Exception as e:
        logger.exception(f"处理失败: {e}")
        return 1

    finally:
        pipeline.close()


if __name__ == '__main__':
    sys.exit(main())
