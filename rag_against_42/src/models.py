from pydantic import BaseModel, Field

from typing import List
import uuid


class MinimalSource(BaseModel):
    """One Retrieved chunk of the corpus"""
    file_path: str
    first_character_index: int
    last_character_index: int


class UnansweredQuestion(BaseModel):
    """A Question without an answer, as read from a database"""
    question_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    question: str


class AnsweredQuestion(UnansweredQuestion):
    """A Question with its reference sources and answer"""
    sources: List[MinimalSource]
    answer: str


class RagDataset(BaseModel):
    """A dataset of questions, answerd or not"""
    rag_questions: List[AnsweredQuestion | UnansweredQuestion]


class MinimalSearchResults(BaseModel):
    """Search output for one question"""
    question_id: str
    question: str
    retrieved_sources: List[MinimalSource]


class MinimalAnswer(MinimalSearchResults):
    """Search output for one question plus generated answer"""
    answer: str


class StudentSearchResults(BaseModel):
    """output file of ans and ans_dataset"""
    search_results: List[MinimalSearchResults]
    k: int


class StudentSearchResultsAndAnswer(BaseModel):
    """output files of ans and ans_data set"""
    search_results: List[MinimalAnswer]
    k: int


class MoulinetteAnsweredQuestion(BaseModel):
    """one Ground of thruth Question stored in the ansquestions"""
    question_id: str
    question: str
    answer: str
    sources: List[MinimalSource]
    difficulty: str
    is_valid: bool


class MoulinetteDataset(BaseModel):
    """Ground-thruth dataset used by evaluate"""
    rag_questions: List[MoulinetteAnsweredQuestion]
