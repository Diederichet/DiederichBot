import random
import re
from dataclasses import dataclass
from typing import Literal

Category = Literal["any", "science", "geography", "culture"]
Difficulty = Literal["any", "easy", "hard"]


def matches_author(guess: str, author: str) -> bool:
    def words(value: str) -> str:
        return " ".join(re.findall(r"[^\W_]+", value.casefold()))

    guess_words = words(guess)
    author_words = words(author)
    return bool(guess_words) and (
        guess_words == author_words
        or (len(guess_words) >= 3 and guess_words in author_words.split())
    )


def roll_dice(notation: str) -> tuple[list[int], int]:
    match = re.fullmatch(
        r"([0-9]{0,2})d([0-9]{1,4})([+-][0-9]{1,4})?", notation.strip(), re.IGNORECASE
    )
    if not match:
        raise ValueError("Use dice notation such as `d20` or `2d6+3`.")
    count, sides, modifier = match.groups()
    count, sides, modifier = int(count or 1), int(sides), int(modifier or 0)
    if not 1 <= count <= 20 or sides < 2:
        raise ValueError("Roll 1–20 dice with 2–9,999 sides each.")
    return [random.randint(1, sides) for _ in range(count)], modifier


@dataclass(frozen=True)
class Question:
    category: str
    difficulty: str
    prompt: str
    answer: str
    distractors: tuple[str, str, str]


QUESTIONS = (
    Question(
        "science",
        "easy",
        "What gas do plants absorb during photosynthesis?",
        "Carbon dioxide",
        ("Oxygen", "Helium", "Argon"),
    ),
    Question(
        "science",
        "easy",
        "Which planet is closest to the Sun?",
        "Mercury",
        ("Venus", "Earth", "Mars"),
    ),
    Question(
        "science",
        "easy",
        "How many legs does an adult insect have?",
        "Six",
        ("Four", "Eight", "Ten"),
    ),
    Question(
        "science",
        "hard",
        "What element has the chemical symbol W?",
        "Tungsten",
        ("Tin", "Tellurium", "Titanium"),
    ),
    Question(
        "science",
        "hard",
        "Which organelle contains most human cellular DNA?",
        "Nucleus",
        ("Ribosome", "Lysosome", "Golgi apparatus"),
    ),
    Question(
        "science",
        "hard",
        "What is the SI unit of electrical capacitance?",
        "Farad",
        ("Tesla", "Henry", "Weber"),
    ),
    Question(
        "geography",
        "easy",
        "What is the capital of Canada?",
        "Ottawa",
        ("Toronto", "Montreal", "Vancouver"),
    ),
    Question(
        "geography",
        "easy",
        "Which ocean is the largest by area?",
        "Pacific",
        ("Atlantic", "Indian", "Arctic"),
    ),
    Question(
        "geography",
        "easy",
        "Which continent contains the Andes?",
        "South America",
        ("Africa", "Asia", "Europe"),
    ),
    Question(
        "geography",
        "hard",
        "What is the capital of Slovenia?",
        "Ljubljana",
        ("Bratislava", "Zagreb", "Skopje"),
    ),
    Question(
        "geography",
        "hard",
        "Which country contains the city of Timbuktu?",
        "Mali",
        ("Chad", "Benin", "Gabon"),
    ),
    Question(
        "geography",
        "hard",
        "Which river flows through Budapest?",
        "Danube",
        ("Rhine", "Elbe", "Po"),
    ),
    Question(
        "culture",
        "easy",
        "Who wrote Pride and Prejudice?",
        "Jane Austen",
        ("Mary Shelley", "Emily Brontë", "Virginia Woolf"),
    ),
    Question(
        "culture",
        "easy",
        "Which chess piece moves diagonally and never travels straight?",
        "Bishop",
        ("King", "Rook", "Knight"),
    ),
    Question(
        "culture",
        "easy",
        "Which instrument has pedals, keys, and strings?",
        "Piano",
        ("Violin", "Trumpet", "Accordion"),
    ),
    Question(
        "culture",
        "hard",
        "Who composed The Rite of Spring?",
        "Igor Stravinsky",
        ("Claude Debussy", "Maurice Ravel", "Gustav Mahler"),
    ),
    Question(
        "culture",
        "hard",
        "Which painter created Las Meninas?",
        "Diego Velázquez",
        ("Francisco Goya", "El Greco", "Peter Paul Rubens"),
    ),
    Question(
        "culture",
        "hard",
        "In a standard game of Go, how many lines run along each board axis?",
        "19",
        ("13", "15", "21"),
    ),
)


def select_question(
    category: Category, difficulty: Difficulty, previous: Question | None = None
) -> Question:
    matches = [
        question
        for question in QUESTIONS
        if (category == "any" or category == question.category)
        and (difficulty == "any" or difficulty == question.difficulty)
    ]
    return random.choice(
        [question for question in matches if question != previous] or matches
    )
