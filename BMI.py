#!/usr/bin/env python3
"""
BMI (Body Mass Index) Calculator - Advanced Version

Calculates the body mass index for adults, classifies it using the WHO
categories and gives a target weight for the healthy range. Supports
multiple calculations and exporting results.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_FILE = SCRIPT_DIR / "bmi_calculator.log"

# Healthy (normal weight) range for adults according to WHO; the same for
# everyone, so the category and the recommendation always agree.
HEALTHY_BMI_MIN = 18.5
HEALTHY_BMI_MAX = 25.0

# Plausible adult measurements; values outside are almost certainly typos.
MIN_HEIGHT_CM, MAX_HEIGHT_CM = 50.0, 280.0
MIN_WEIGHT_KG, MAX_WEIGHT_KG = 2.0, 650.0


@dataclass(frozen=True)
class BmiCategory:
    name: str
    emoji: str
    severity: str
    lower: float
    upper: float


# Upper bounds are exclusive: a BMI of exactly 25.0 is overweight.
BMI_CATEGORIES: tuple[BmiCategory, ...] = (
    BmiCategory("starvation", "🚨", "critical", 0, 16),
    BmiCategory("severe underweight", "⚠️", "high", 16, 17),
    BmiCategory("underweight", "⚠️", "medium", 17, HEALTHY_BMI_MIN),
    BmiCategory("normal weight", "✅", "none", HEALTHY_BMI_MIN, HEALTHY_BMI_MAX),
    BmiCategory("overweight", "⚠️", "medium", HEALTHY_BMI_MAX, 30),
    BmiCategory("obesity class I", "🚨", "high", 30, 35),
    BmiCategory("obesity class II", "🚨", "critical", 35, 40),
    BmiCategory("extreme obesity", "🔴", "critical", 40, float("inf")),
)


def setup_logging() -> None:
    """Log to a file next to the script (called by main, not on import)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8")],
    )


def calculate_bmi(weight_kg: float, height_cm: float) -> float:
    """Calculates BMI based on weight (kg) and height (cm)."""
    return weight_kg / ((height_cm / 100) ** 2)


def classify_bmi(bmi: float) -> BmiCategory:
    """Returns the WHO category for a BMI value."""
    for category in BMI_CATEGORIES:
        if category.lower <= bmi < category.upper:
            return category
    raise ValueError(f"BMI must be positive, got {bmi}")


def percent_difference(bmi: float, target: float) -> float:
    """Calculates the percentage difference between BMI and the target."""
    return round(((bmi / target) - 1) * 100, 2)


def target_weight(height_cm: float, target_bmi: float) -> float:
    """Calculates the weight (kg) that gives ``target_bmi`` at this height."""
    return target_bmi * (height_cm / 100) ** 2


def recommendations(name: str, weight_kg: float, height_cm: float, bmi: float) -> list[str]:
    """Recommendation lines, consistent with the WHO category of ``bmi``."""
    healthy = f"{HEALTHY_BMI_MIN} - {HEALTHY_BMI_MAX}"
    if bmi < HEALTHY_BMI_MIN:
        goal = target_weight(height_cm, HEALTHY_BMI_MIN)
        return [
            f"{name}, you are underweight.",
            f"Your BMI is {abs(percent_difference(bmi, HEALTHY_BMI_MIN)):.2f}% below the healthy range.",
            f"Target weight (BMI {HEALTHY_BMI_MIN}): {goal:.2f} kg",
            f"You should gain ~{goal - weight_kg:.2f} kg.",
        ]
    if bmi >= HEALTHY_BMI_MAX:
        goal = target_weight(height_cm, HEALTHY_BMI_MAX)
        return [
            f"{name}, you are above the healthy range.",
            f"Your BMI is {percent_difference(bmi, HEALTHY_BMI_MAX):.2f}% above the healthy range.",
            f"Target weight (BMI below {HEALTHY_BMI_MAX}): {goal:.2f} kg",
            f"You should lose ~{weight_kg - goal:.2f} kg.",
        ]
    return [
        f"Congratulations, {name}! Your weight is normal!",
        f"You are in the healthy range {healthy}.",
        "Keep up a healthy lifestyle!",
    ]


def read_float(prompt: str, minimum: float, maximum: float, unit: str) -> float:
    """Reads a number within [minimum, maximum]."""
    while True:
        try:
            value = float(input(prompt).replace(",", "."))
        except ValueError:
            print("❌ Invalid value! Enter a number.")
            continue
        if not minimum <= value <= maximum:
            print(f"❌ Enter a value between {minimum:g} and {maximum:g} {unit}.")
            if unit == "cm" and 0.5 <= value <= 2.8:
                print(f"   It looks like meters – did you mean {value * 100:g} cm?")
            continue
        return value


def export_result(
    name: str,
    weight_kg: float,
    height_cm: float,
    bmi: float,
    category: str,
    recommendation_text: str,
    directory: Path = SCRIPT_DIR,
) -> Path | None:
    """Exports the result to a timestamped text file in ``directory``."""
    file_path = directory / f"bmi_result_{datetime.now():%Y%m%d_%H%M%S}.txt"
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("=" * 50 + "\n")
            f.write("📊 BMI CALCULATION RESULT\n")
            f.write("=" * 50 + "\n\n")
            f.write(f"Date: {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            f.write(f"Name: {name}\n")
            f.write(f"Weight: {weight_kg} kg\n")
            f.write(f"Height: {height_cm} cm\n\n")
            f.write(f"BMI: {bmi:.2f}\n")
            f.write(f"Category: {category}\n\n")
            f.write("RECOMMENDATIONS:\n")
            f.write(recommendation_text + "\n\n")
            f.write("=" * 50 + "\n")
            f.write("ℹ️  Remember: BMI is only an approximate indicator.\n")
            f.write("   Consult a doctor about health matters!\n")
            f.write("=" * 50 + "\n")
    except OSError as e:
        print(f"\n❌ File write error: {e}")
        logging.error(f"Export error: {e}")
        return None
    print(f"\n💾 Result saved to file: {file_path}")
    logging.info(f"Result exported to {file_path.name}")
    return file_path


def run_session(name: str, weight_kg: float, height_cm: float) -> tuple[float, BmiCategory, str]:
    """Calculates and prints the BMI with recommendations.

    Returns:
        (bmi, category, recommendation_text)
    """
    bmi = calculate_bmi(weight_kg, height_cm)
    category = classify_bmi(bmi)
    # No personal data (name, weight) in the log.
    logging.info(f"Calculated BMI: {bmi:.2f} ({category.name})")

    print("\n" + "=" * 50)
    print(f"{category.emoji}  Your BMI: {bmi:.2f}")
    print(f"   Category: {category.name}")
    print(f"   Healthy range (WHO, adults): {HEALTHY_BMI_MIN} - {HEALTHY_BMI_MAX}")
    print("=" * 50)

    lines = recommendations(name, weight_kg, height_cm, bmi)
    print(f"\n💡 {lines[0]}")
    for line in lines[1:]:
        print(f"   {line}")
    return bmi, category, "\n".join(lines)


def main() -> None:
    """Main program function."""
    setup_logging()
    print("=" * 50)
    print("📊 BMI CALCULATOR - ADVANCED".center(50))
    print("=" * 50)
    logging.info("BMI calculator started")

    try:
        while True:
            name = input("\n👤 What's your name? ").strip() or "Friend"
            print(f"\n🤝 Nice to meet you, {name}!\n")

            weight = read_float("⚖️  Enter your weight (kg): ", MIN_WEIGHT_KG, MAX_WEIGHT_KG, "kg")
            height = read_float("📏 Enter your height (cm): ", MIN_HEIGHT_CM, MAX_HEIGHT_CM, "cm")

            bmi, category, recommendation_text = run_session(name, weight, height)

            print("\n" + "=" * 50)
            print("ℹ️  Remember: BMI is only an approximate indicator for adults.")
            print("   Consult a doctor about health matters!")
            print("=" * 50)

            if input("\n💾 Save the result to a file? (Y/N) [N]: ").strip().upper() == "Y":
                export_result(name, weight, height, bmi, category.name, recommendation_text)

            print("\n" + "-" * 50)
            if input("🔄 Calculate again? (Y/N) [N]: ").strip().upper() != "Y":
                print("\n👋 Thank you for using the BMI calculator!")
                print("   Take care of your health! 💚\n")
                logging.info("Calculator stopped")
                break
            print("\n" + "=" * 50)

    except (KeyboardInterrupt, EOFError):
        print("\n\n👋 Interrupted by the user")
        logging.info("Interrupted by the user")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ Critical error: {e}")
        logging.critical(f"Critical error: {e}", exc_info=True)
        sys.exit(1)
