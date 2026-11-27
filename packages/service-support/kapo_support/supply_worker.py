"""Local Kafka transport for reliable owner outbox and inbox processing."""

import logging
from collections.abc import Callable
from importlib import import_module
from time import sleep
from typing import Any

from django.db import close_old_connections

from .events import EventConsumer, OutboxRelay, Publish, kafka_publisher

SUPPLY_TOPIC = "kapo.supply.events"
logger = logging.getLogger(__name__)


def run_worker(
    group: str,
    build_handler: Callable[[Publish], EventConsumer],
    maintenance: Callable[[], bool] | None = None,
) -> None:
    kafka = import_module("confluent_kafka")
    broker = "kafka:9092"
    producer = kafka.Producer({"bootstrap.servers": broker, "enable.idempotence": True})
    publish = kafka_publisher(producer)
    handler = build_handler(publish)
    relay = OutboxRelay(SUPPLY_TOPIC, publish)
    stream = kafka.Consumer(
        {
            "bootstrap.servers": broker,
            "group.id": group,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    stream.subscribe([SUPPLY_TOPIC])
    try:
        while True:
            close_old_connections()
            try:
                relayed = relay.run_once()
                if maintenance is not None:
                    maintenance()
            except (OSError, RuntimeError):
                logger.warning("Supply worker maintenance will retry")
                sleep(1)
                relayed = False
            record = stream.poll(0 if relayed else 1)
            if record is None:
                continue
            if record.error():
                raise kafka.KafkaException(record.error())

            def commit(message: Any = record) -> None:
                offsets = stream.commit(message=message, asynchronous=False) or ()
                if any(offset.error for offset in offsets):
                    raise RuntimeError("The supply offset could not be committed")

            handler.handle(
                record.value(),
                source=(record.topic(), record.partition(), record.offset()),
                commit=commit,
            )
    finally:
        stream.close()
