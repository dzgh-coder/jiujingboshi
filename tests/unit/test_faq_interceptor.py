import pytest


class TestFAQInterceptor:
    def test_cosine_similarity_identical(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        v = [0.1, 0.2, 0.3]
        assert FAQInterceptor._cosine_similarity(v, v) == pytest.approx(1.0)

    def test_cosine_similarity_orthogonal(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert FAQInterceptor._cosine_similarity(a, b) == 0.0

    def test_cosine_similarity_negative(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        a = [1.0, 0.0]
        b = [-1.0, 0.0]
        assert FAQInterceptor._cosine_similarity(a, b) == -1.0
