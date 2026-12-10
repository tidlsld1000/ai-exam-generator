
import json
from pathlib import Path

import numpy as np
import faiss
import joblib

from sklearn.feature_extraction.text import (
    TfidfVectorizer
)


class ExamRAGEngine:

    def __init__(self):

        self.vectorizer = None
        self.index = None
        self.documents = []
        self.dimension = 0

    @staticmethod
    def normalize(text):

        return " ".join(
            str(text).casefold().split()
        )

    def build(self, documents):

        if not documents:
            raise ValueError("검색 문서 없음")

        self.documents = list(documents)

        texts = [
            f"{d['topic']} {d['document']}"
            for d in self.documents
        ]

        self.vectorizer = TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 4),
            max_features=4096,
            sublinear_tf=True,
            norm="l2",
            dtype=np.float32
        )

        matrix = self.vectorizer.fit_transform(
            texts
        )

        vectors = np.ascontiguousarray(
            matrix.toarray(),
            dtype=np.float32
        )

        faiss.normalize_L2(vectors)

        self.dimension = vectors.shape[1]

        self.index = faiss.IndexFlatIP(
            self.dimension
        )

        self.index.add(vectors)

        return {
            "documents": len(self.documents),
            "dimension": self.dimension,
            "index_size": self.index.ntotal
        }

    def search(
        self,
        query,
        exam_name,
        topic=None,
        top_k=5,
        min_score=0.01
    ):

        if self.index is None:
            raise RuntimeError("검색 인덱스 없음")

        if not str(query).strip():
            raise ValueError("검색어 입력 필요")

        if not str(exam_name).strip():
            raise ValueError("시험명 입력 필요")

        if top_k < 1:
            raise ValueError("top_k는 1 이상")

        if not 0 <= min_score <= 1:
            raise ValueError("유사도 범위 오류")

        exam_key = self.normalize(exam_name)

        topic_key = (
            self.normalize(topic)
            if topic else None
        )

        query_vector = (
            self.vectorizer.transform([query])
        )

        if query_vector.nnz == 0:
            return []

        query_vector = np.ascontiguousarray(
            query_vector.toarray(),
            dtype=np.float32
        )

        faiss.normalize_L2(query_vector)

        # 소규모 MVP이므로 전체 문서 검색 후
        # 시험 및 과목 필터 적용
        scores, indices = self.index.search(
            query_vector,
            self.index.ntotal
        )

        results = []

        for score, idx in zip(
            scores[0],
            indices[0]
        ):

            if idx < 0:
                continue

            document = self.documents[int(idx)]

            if self.normalize(
                document["exam"]
            ) != exam_key:
                continue

            if topic_key and self.normalize(
                document["topic"]
            ) != topic_key:
                continue

            if float(score) < min_score:
                continue

            result = document.copy()

            result["similarity"] = round(
                min(1.0, max(0.0, float(score))),
                6
            )

            results.append(result)

            if len(results) >= top_k:
                break

        return results

    def save(self, directory):

        if self.index is None:
            raise RuntimeError("저장할 인덱스 없음")

        directory = Path(directory)

        directory.mkdir(
            parents=True,
            exist_ok=True
        )

        joblib.dump(
            self.vectorizer,
            directory / "tfidf_vectorizer.joblib"
        )

        faiss.write_index(
            self.index,
            str(directory / "faiss.index")
        )

        (directory / "documents.json").write_text(
            json.dumps(
                self.documents,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

    def load(self, directory):

        directory = Path(directory)

        # 프로젝트에서 직접 생성한
        # 신뢰할 수 있는 파일만 로드할 것
        self.vectorizer = joblib.load(
            directory / "tfidf_vectorizer.joblib"
        )

        self.index = faiss.read_index(
            str(directory / "faiss.index")
        )

        self.documents = json.loads(
            (directory / "documents.json")
            .read_text(encoding="utf-8")
        )

        self.dimension = self.index.d

        if self.index.ntotal != len(self.documents):
            raise ValueError("인덱스 문서 개수 불일치")

        if len(self.vectorizer.vocabulary_) != self.dimension:
            raise ValueError("벡터 차원 불일치")

        return self
