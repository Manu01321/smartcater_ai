"""Management command to train and evaluate the workforce Scikit-learn model."""

import json

from django.core.management.base import BaseCommand

from apps.ml_engine.trainer import train_and_evaluate_model


class Command(BaseCommand):
    help = "Train the multi-output workforce RandomForest model and generate evaluation plots."

    def add_arguments(self, parser):
        parser.add_argument(
            "--bootstrap",
            action="store_true",
            help="Allow using the domain-calibrated historical CSV dataset when < 30 real events exist.",
        )

    def handle(self, *args, **options):
        metadata = train_and_evaluate_model(allow_bootstrap=options["bootstrap"])
        self.stdout.write(self.style.SUCCESS("ML Workforce Model trained successfully!"))
        self.stdout.write(json.dumps(metadata, indent=2))
