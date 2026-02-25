"""消费者数据库设置脚本

为下游查询系统创建只读用户和必要的数据库对象。
"""

import argparse
import getpass
import sys


def setup_postgres_reader(host, port, database, admin_user, admin_password, reader_password):
    """设置PostgreSQL只读用户"""
    import psycopg2
    from psycopg2.sql import Identifier

    print(f"连接到 PostgreSQL: {host}:{port}/{database}")

    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            database=database,
            user=admin_user,
            password=admin_password
        )
        conn.autocommit = True
        cur = conn.cursor()

        # 创建只读用户
        print(f"创建只读用户: soc_reader")
        cur.execute(f"""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT FROM pg_user WHERE usename = 'soc_reader') THEN
                    CREATE USER soc_reader WITH PASSWORD %s;
                ELSE
                    ALTER USER soc_reader WITH PASSWORD %s;
                END IF;
            END
            $$;
        """, (reader_password, reader_password))

        # 授予连接权限
        cur.execute(f"GRANT CONNECT ON DATABASE {Identifier(database)} TO soc_reader")

        # 授予schema使用权限
        cur.execute(f"GRANT USAGE ON SCHEMA public TO soc_reader")

        # 授予表只读权限
        cur.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO soc_reader")

        # 为未来创建的表设置默认权限
        cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO soc_reader")

        # 授予序列使用权限
        cur.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO soc_reader")

        print("✓ PostgreSQL只读用户设置完成")

        cur.close()
        conn.close()

    except Exception as e:
        print(f"✗ 设置失败: {e}")
        return False

    return True


def setup_neo4j_reader(uri, reader_password):
    """设置Neo4j只读用户"""
    try:
        from neo4j import GraphDatabase
    except ImportError:
        print("Neo4j客户端未安装，跳过Neo4j设置")
        return True

    print(f"连接到 Neo4j: {uri}")

    try:
        driver = GraphDatabase.driver(
            uri,
            auth=("neo4j", reader_password)  # 假设使用管理员密码
        )

        with driver.session() as session:
            # 创建只读用户
            print("创建只读用户: soc_reader")
            try:
                session.run("""
                    CREATE USER soc_reader IF NOT EXISTS
                    SET PASSWORD $password
                    SET STATUS ACTIVE
                """, password=reader_password)
            except Exception as e:
                if "already exists" not in str(e):
                    raise

            # 授予只读权限
            session.run("GRANT ACCESS ON DATABASE neo4j TO soc_reader")
            session.run("GRANT MATCH ON GRAPH * NODES * TO soc_reader")
            session.run("GRANT MATCH ON GRAPH * RELATIONSHIPS * TO soc_reader")
            session.run("GRANT TRAVERSE ON GRAPH * TO soc_reader")

            print("✓ Neo4j只读用户设置完成")

        driver.close()

    except Exception as e:
        print(f"✗ 设置失败: {e}")
        return False

    return True


def create_env_file(output_path):
    """创建环境变量文件"""
    content = """# SoC Knowledge Base - Consumer System Configuration

# PostgreSQL (只读用户)
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=soc_knowledge
POSTGRES_USER=soc_reader
POSTGRES_PASSWORD={reader_password}

# Neo4j (只读用户)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=soc_reader
NEO4J_PASSWORD={reader_password}
"""

    with open(output_path, 'w') as f:
        f.write(content)

    print(f"✓ 环境变量文件已创建: {output_path}")
    print(f"  请根据实际情况修改配置")


def main():
    parser = argparse.ArgumentParser(
        description="设置消费者系统的只读数据库用户"
    )

    parser.add_argument(
        '--postgres-host',
        default='localhost',
        help='PostgreSQL主机'
    )

    parser.add_argument(
        '--postgres-port',
        type=int,
        default=5432,
        help='PostgreSQL端口'
    )

    parser.add_argument(
        '--postgres-db',
        default='soc_knowledge',
        help='PostgreSQL数据库名'
    )

    parser.add_argument(
        '--neo4j-uri',
        default='bolt://localhost:7687',
        help='Neo4j URI'
    )

    parser.add_argument(
        '--admin-user',
        default='postgres',
        help='数据库管理员用户'
    )

    parser.add_argument(
        '--reader-password',
        help='只读用户密码（不输入则提示输入）'
    )

    parser.add_argument(
        '--admin-password',
        help='管理员密码（不输入则提示输入）'
    )

    parser.add_argument(
        '--output-env',
        default='.env.consumer',
        help='输出环境变量文件路径'
    )

    args = parser.parse_args()

    # 获取密码
    reader_password = args.reader_password or getpass.getpass("只读用户密码: ")
    admin_password = args.admin_password or getpass.getpass("数据库管理员密码: ")

    print("=" * 60)
    print("SoC知识库 - 消费者系统数据库设置")
    print("=" * 60)
    print()

    success = True

    # 设置PostgreSQL
    if not setup_postgres_reader(
        args.postgres_host,
        args.postgres_port,
        args.postgres_db,
        args.admin_user,
        admin_password,
        reader_password
    ):
        success = False

    print()

    # 设置Neo4j（使用相同的密码）
    if not setup_neo4j_reader(
        args.neo4j_uri,
        reader_password
    ):
        success = False

    print()

    # 创建环境变量文件
    if success:
        create_env_file(args.output_env)

        print()
        print("=" * 60)
        print("设置完成!")
        print("=" * 60)
        print()
        print("下一步:")
        print(f"1. 将 {args.output_env} 复制到查询系统项目")
        print("2. 根据实际情况修改配置")
        print("3. 使用以下方式测试连接:")
        print()
        print("   from sdk.client import create_client")
        print(f"   client = create_client(postgres_password='{reader_password}')")
        print("   stats = client.get_stats()")
        print("   print(stats)")
        print()

    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
