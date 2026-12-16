from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = BASE_DIR / "data" / "sales.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE channels (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL
);

CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price REAL NOT NULL
);

CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    segment TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    order_no TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0
);

CREATE TABLE refunds (
    id INTEGER PRIMARY KEY,
    order_item_id INTEGER NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    amount REAL NOT NULL,
    refund_date TEXT NOT NULL
);

CREATE TABLE inventory (
    product_id INTEGER PRIMARY KEY REFERENCES products(id),
    quantity INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE campaigns (
    id INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    month TEXT NOT NULL,
    spend REAL NOT NULL,
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    conversions INTEGER NOT NULL
);

CREATE INDEX idx_orders_date ON orders(order_date);
CREATE INDEX idx_orders_channel ON orders(channel_id);
CREATE INDEX idx_customers_region ON customers(region);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_order_items_product ON order_items(product_id);
"""

CHANNELS = [
    (1, "天猫", "marketplace"),
    (2, "京东", "marketplace"),
    (3, "抖音", "social"),
    (4, "官网", "direct"),
    (5, "线下门店", "offline"),
]
REGIONS = ["华东", "华南", "华北", "西南", "东北"]
SEGMENTS = ["新客", "成长客户", "核心客户", "高价值客户"]
CATEGORIES = ["数码", "家居", "美妆", "服饰", "食品"]
PRODUCT_NAMES = {
    "数码": ["降噪耳机", "智能手表", "便携音箱", "机械键盘", "移动电源"],
    "家居": ["香薰机", "收纳套装", "护眼台灯", "厨房刀具", "记忆枕"],
    "美妆": ["精华液", "防晒霜", "面膜套装", "口红礼盒", "洁面乳"],
    "服饰": ["通勤外套", "运动鞋", "针织衫", "双肩包", "休闲裤"],
    "食品": ["坚果礼盒", "手冲咖啡", "低糖饼干", "茶叶礼盒", "即食燕麦"],
}
REFUND_REASONS = ["质量问题", "物流破损", "尺寸不符", "不喜欢", "重复下单"]


def build_database(output: Path, seed: int = 42) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()

    random.seed(seed)
    connection = sqlite3.connect(output)
    try:
        connection.executescript(SCHEMA)
        connection.executemany("INSERT INTO channels VALUES (?, ?, ?)", CHANNELS)

        products: list[tuple] = []
        product_id = 1
        for category in CATEGORIES:
            for name in PRODUCT_NAMES[category]:
                base_price = random.choice([59, 89, 129, 199, 299, 499, 799, 1299])
                products.append((product_id, f"SKU-{product_id:04d}", name, category, float(base_price)))
                product_id += 1
        connection.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", products)

        customers: list[tuple] = []
        for customer_id in range(1, 181):
            region = random.choices(REGIONS, weights=[34, 24, 20, 13, 9], k=1)[0]
            created = date(2025, 1, 1) + timedelta(days=random.randint(0, 650))
            customers.append(
                (
                    customer_id,
                    f"客户{customer_id:03d}",
                    region,
                    random.choice(SEGMENTS),
                    created.isoformat(),
                )
            )
        connection.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers)

        orders = []
        order_items = []
        refunds = []
        item_id = 1
        current = date(2026, 1, 1)
        end = date(2026, 9, 30)
        order_id = 1
        while current <= end:
            orders_today = random.randint(3, 9)
            for _ in range(orders_today):
                customer = random.choice(customers)
                region = customer[2]
                channel_id = random.choices([1, 2, 3, 4, 5], weights=[28, 24, 20, 17, 11], k=1)[0]
                if current >= date(2026, 7, 1) and region == "华东" and channel_id == 3:
                    if random.random() < 0.48:
                        continue
                status = random.choices(
                    ["completed", "cancelled", "refunded"], weights=[86, 8, 6], k=1
                )[0]
                order_no = f"SO{current:%Y%m%d}{order_id:05d}"
                orders.append((order_id, order_no, customer[0], channel_id, current.isoformat(), status))

                for _ in range(random.randint(1, 4)):
                    product = random.choice(products)
                    quantity = random.randint(1, 3)
                    discount = random.choice([0.0, 0.0, 0.05, 0.1, 0.15])
                    order_items.append(
                        (item_id, order_id, product[0], quantity, product[4], discount)
                    )
                    if status == "refunded" or random.random() < 0.025:
                        refund_amount = round(quantity * product[4] * (1 - discount), 2)
                        refunds.append(
                            (
                                len(refunds) + 1,
                                item_id,
                                random.choice(REFUND_REASONS),
                                refund_amount,
                                (current + timedelta(days=random.randint(1, 12))).isoformat(),
                            )
                        )
                    item_id += 1
                order_id += 1
            current += timedelta(days=1)

        connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
        connection.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?)", order_items)
        connection.executemany("INSERT INTO refunds VALUES (?, ?, ?, ?, ?)", refunds)

        inventory = []
        for product in products:
            quantity = random.randint(10, 900)
            inventory.append((product[0], quantity, "2026-10-01"))
        connection.executemany("INSERT INTO inventory VALUES (?, ?, ?)", inventory)

        campaigns = []
        campaign_id = 1
        month = date(2026, 1, 1)
        while month <= date(2026, 9, 1):
            for channel_id in range(1, 6):
                impressions = random.randint(50_000, 500_000)
                clicks = int(impressions * random.uniform(0.015, 0.06))
                conversions = int(clicks * random.uniform(0.03, 0.12))
                spend = round(random.uniform(20_000, 120_000), 2)
                campaigns.append(
                    (
                        campaign_id,
                        channel_id,
                        f"{month:%Y-%m}",
                        spend,
                        impressions,
                        clicks,
                        conversions,
                    )
                )
                campaign_id += 1
            year = month.year + (1 if month.month == 12 else 0)
            month = date(year, 1 if month.month == 12 else month.month + 1, 1)
        connection.executemany("INSERT INTO campaigns VALUES (?, ?, ?, ?, ?, ?, ?)", campaigns)
        connection.commit()
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the synthetic e-commerce database")
    parser.add_argument("--output", type=Path, default=DEFAULT_DB)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    build_database(args.output, args.seed)
    print(f"Sales database created: {args.output}")
    print(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    main()
