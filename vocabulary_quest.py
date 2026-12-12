# Vocabulary Quest
# Han Bhone Hset
# CIS 117
# 12/11/2026
#
# this program helps you learn new words in another language.
# gemini makes 10 words about a topic and then a quiz about them.
# the words and the quiz score get saved in a sqlite database.

from tkinter import *
from google import genai
import json
import os
import sqlite3
from datetime import datetime

API_KEY = ""

MODEL = "gemini-3.6-flash"

# save the database in the same folder as this file
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vocabulary.db")
LETTERS = ["A", "B", "C", "D"]


# Gemini functions

def ask_gemini(prompt):
    """sends the prompt to gemini and gives back the answer as a list"""
    client = genai.Client(api_key=API_KEY)
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    # gemini gives back text, json.loads makes it a list I can use
    text = response.text.replace("```json", "").replace("```", "")
    return json.loads(text)


def get_words(language, topic):
    """gets 10 words from gemini, each word is a dictionary"""
    prompt = f"""give me 10 {language} words about {topic} for a beginner.
for each word i need the word in {language}, what it means in english,
an easy sentence in {language} with the word, and that sentence in english.
just send json like this:
[{{"word": "...", "translation": "...", "sentence": "...", "sentence_translation": "..."}}]"""

    words = ask_gemini(prompt)
    return words[:10]   # only 10 words


def get_quiz(language, words):
    """gets a 5 question quiz from gemini using the words"""
    # put all the words in one string for the prompt
    word_list = ""
    for w in words:
        word_list += w["word"] + " = " + w["translation"] + "\n"

    prompt = f"""make a quiz with 5 multiple choice questions for someone learning {language}.
only use these words:
{word_list}
mix these kinds of questions:
- pick the right english meaning of a word
- pick the word that fills the blank in a {language} sentence (use ____ for the blank
  and put the sentence in english in parentheses)
- pick the word that matches a meaning
every question has 4 options and only 1 right answer.
"answer" is the letter of the right option (A, B, C or D). don't use the same letter every time.
just send json like this:
[{{"question": "...", "options": ["...", "...", "...", "..."], "answer": "A"}}]"""

    quiz = ask_gemini(prompt)

    # only keep questions with 4 options and an answer from A to D
    good_questions = []
    for q in quiz:
        answer = q["answer"].strip().upper()[:1]   # just the first letter, like "B"
        if len(q["options"]) == 4 and answer in LETTERS:
            q["answer"] = answer
            good_questions.append(q)
    return good_questions[:5]


def calculate_score(quiz, user_answers):
    """checks the answers and counts how many are right"""
    score = 0
    for i in range(len(quiz)):
        # missing answers count as wrong
        if i < len(user_answers) and user_answers[i] == quiz[i]["answer"]:
            score += 1
    return score


# Database functions

def create_database():
    """makes the tables if they don't exist"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("""CREATE TABLE IF NOT EXISTS sessions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        language TEXT,
                        topic TEXT,
                        date TEXT,
                        score INTEGER,
                        total INTEGER)""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS words (
                        session_id INTEGER,
                        word TEXT,
                        translation TEXT,
                        sentence TEXT,
                        sentence_translation TEXT)""")
    conn.commit()
    conn.close()


def save_words(language, topic, words):
    """saves the language, topic and words, returns the session id"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    date = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute("INSERT INTO sessions (language, topic, date) VALUES (?, ?, ?)",
                   (language, topic, date))
    session_id = cursor.lastrowid

    for w in words:
        cursor.execute("INSERT INTO words VALUES (?, ?, ?, ?, ?)",
                       (session_id, w["word"], w["translation"],
                        w["sentence"], w["sentence_translation"]))
    conn.commit()
    conn.close()
    return session_id


def save_score(session_id, score, total):
    """saves the quiz score"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("UPDATE sessions SET score = ?, total = ? WHERE id = ?",
                   (score, total, session_id))
    conn.commit()
    conn.close()


def get_history():
    """gets all saved sessions with their words, as a list of dictionaries"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, language, topic, date, score, total FROM sessions ORDER BY id DESC")
    rows = cursor.fetchall()

    history = []
    for row in rows:
        session = {"language": row[1], "topic": row[2], "date": row[3],
                   "score": row[4], "total": row[5]}
        # words for this session
        cursor.execute("SELECT word, translation FROM words WHERE session_id = ?", (row[0],))
        session["words"] = cursor.fetchall()
        history.append(session)

    conn.close()
    return history


# GUI

class Window():

    def __init__(self):
        """builds the window"""
        # variables to keep the data
        self.language = ""
        self.topic = ""
        self.words = []
        self.quiz = []
        self.session_id = 0

        create_database()

        self.window = Tk()
        self.window.title("Vocabulary Quest")

        Label(self.window, text="Enter language: ").grid(row=1, column=0, sticky=W)
        self.language_entry = Entry(self.window, width=20)
        self.language_entry.grid(row=1, column=1, sticky=W)

        Label(self.window, text="Enter topic: ").grid(row=2, column=0, sticky=W)
        self.topic_entry = Entry(self.window, width=20)
        self.topic_entry.grid(row=2, column=1, sticky=W)

        Button(self.window, text="GET WORDS", width=12, command=self.get_words_click).grid(row=3, column=0, sticky=W)
        Button(self.window, text="START QUIZ", width=12, command=self.start_quiz_click).grid(row=3, column=1, sticky=W)
        Button(self.window, text="HISTORY", width=12, command=self.history_click).grid(row=3, column=2, sticky=W)

        Label(self.window, text="Your answers: ").grid(row=4, column=0, sticky=W)

        # one drop down for each question, "-" means no answer yet
        answer_frame = Frame(self.window)
        answer_frame.grid(row=4, column=1, columnspan=2, sticky=W)
        self.answer_vars = []
        for i in range(5):
            var = StringVar(value="-")
            Label(answer_frame, text=str(i + 1) + ":").grid(row=0, column=i * 2)
            menu = OptionMenu(answer_frame, var, "A", "B", "C", "D")
            menu.config(width=2)
            menu.grid(row=0, column=i * 2 + 1)
            self.answer_vars.append(var)
        Button(answer_frame, text="SUBMIT", width=12, command=self.submit_click).grid(row=0, column=10, padx=10)

        self.output = Text(self.window, width=75, height=25, wrap=WORD)
        self.output.grid(row=5, column=0, columnspan=3, sticky=NSEW)

        # scrollbar for the output box
        scrollbar = Scrollbar(self.window, command=self.output.yview)
        scrollbar.grid(row=5, column=3, sticky=NS)
        self.output.config(yscrollcommand=scrollbar.set)

        self.show("Welcome to Vocabulary Quest!\n\nEnter a language and a topic then click GET WORDS.")
        self.window.mainloop()

    def show(self, text):
        """clears the output box and shows the text"""
        self.output.config(state=NORMAL)
        self.output.delete("1.0", END)
        self.output.insert(END, text)
        self.output.config(state=DISABLED)   # so the user can't type in it

    def get_words_click(self):
        """runs when GET WORDS is clicked, gets the words and shows them"""
        self.language = self.language_entry.get().strip()
        self.topic = self.topic_entry.get().strip()

        # make sure both boxes are filled in
        if self.language == "" or self.topic == "":
            self.show("Please enter a language and a topic.")
            return

        self.quiz = []   # new words, so the old quiz can't be submitted anymore

        self.show("Getting words from Gemini, please wait...")
        self.window.update()   # so "please wait" shows up

        try:
            self.words = get_words(self.language, self.topic)
        except Exception as error:
            self.show("Something went wrong, please try again.\n\nError: " + str(error))
            return

        # save to the database
        self.session_id = save_words(self.language, self.topic, self.words)

        # show the words
        text = self.language + " words about " + self.topic + "\n\n"
        number = 1
        for w in self.words:
            text += str(number) + ". " + w["word"] + " = " + w["translation"] + "\n"
            text += "    " + w["sentence"] + "\n"
            text += "    " + w["sentence_translation"] + "\n\n"
            number += 1
        text += "When you are ready click START QUIZ."
        self.show(text)

    def start_quiz_click(self):
        """runs when START QUIZ is clicked, gets the quiz and shows it"""
        if len(self.words) == 0:
            self.show("Please click GET WORDS first.")
            return

        self.show("Making your quiz, please wait...")
        self.window.update()

        try:
            self.quiz = get_quiz(self.language, self.words)
        except Exception as error:
            self.show("Something went wrong, please try again.\n\nError: " + str(error))
            return

        if len(self.quiz) < 5:
            self.show("Gemini did not make enough questions. Please click START QUIZ again.")
            return

        # show each question and its options
        text = "QUIZ\n\n"
        for i in range(len(self.quiz)):
            q = self.quiz[i]
            text += str(i + 1) + ". " + q["question"] + "\n"
            for j in range(4):
                text += "    " + LETTERS[j] + ") " + q["options"][j] + "\n"
            text += "\n"
        text += "Pick your answers in the drop downs then click SUBMIT."
        self.show(text)

        # reset the drop downs for the new quiz
        for var in self.answer_vars:
            var.set("-")

    def submit_click(self):
        """runs when SUBMIT is clicked, checks the answers, shows and saves the score"""
        if len(self.quiz) == 0:
            self.show("Please click START QUIZ first.")
            return

        # get the answer from each drop down
        answers = []
        for var in self.answer_vars:
            answers.append(var.get())

        score = calculate_score(self.quiz, answers)
        total = len(self.quiz)
        save_score(self.session_id, score, total)

        # show the results
        text = "RESULTS\n\n"
        for i in range(total):
            q = self.quiz[i]
            correct = q["answer"]
            correct_word = q["options"][LETTERS.index(correct)]

            your_answer = answers[i]
            if your_answer == "-":
                your_answer = "no answer"

            if your_answer == correct:
                result = "Correct!"
            else:
                result = "Wrong"

            text += str(i + 1) + ". " + q["question"] + "\n"
            text += "    Your answer: " + your_answer + "  -  " + result + "\n"
            text += "    Correct answer: " + correct + ") " + correct_word + "\n\n"

        text += "Final score: " + str(score) + " out of " + str(total)
        self.show(text)
        self.quiz = []   # quiz is done

    def history_click(self):
        """runs when HISTORY is clicked, shows the saved words and scores"""
        history = get_history()
        if len(history) == 0:
            self.show("Nothing is saved yet.")
            return

        text = "HISTORY\n\n"
        for session in history:
            text += session["date"] + "  -  " + session["language"] + ", " + session["topic"] + "\n"

            if session["score"] is None:
                text += "Quiz score: no quiz yet\n"
            else:
                text += "Quiz score: " + str(session["score"]) + " out of " + str(session["total"]) + "\n"

            word_list = []
            for word in session["words"]:
                word_list.append(word[0] + " = " + word[1])
            text += "Words: " + ", ".join(word_list) + "\n\n"

        self.show(text)


if __name__ == "__main__":
    main_window = Window()
