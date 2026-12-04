from django.test import TestCase
from django.urls import reverse

from haystack import connections

from widgy.contrib.page_builder.models import Html, MainContent
from widgy.signals import widgy_pre_index

from widgy_blog.models import Blog
from widgy_blog.search_indexes import BlogIndex

from .utils import commit, edit, make_blog, site, tomorrow, working_layout


def add_html(blog, content):
    main = next(
        child for child in working_layout(blog).get_children()
        if isinstance(child, MainContent)
    )
    return main.add_child(site, Html, content=content)


class BlogIndexTest(TestCase):
    def setUp(self):
        self.index = BlogIndex()

    def prepare(self, blog):
        return self.index.full_prepare(Blog.objects.get(pk=blog.pk))

    def test_is_registered_with_haystack(self):
        index = connections['default'].get_unified_index().get_index(Blog)
        self.assertIsInstance(index, BlogIndex)

    def test_index_queryset_is_published_blogs(self):
        published = make_blog(title='Published')
        make_blog(title='Draft', publish=False)
        commit(make_blog(title='Scheduled', publish=False), publish_at=tomorrow())
        self.assertEqual(list(self.index.index_queryset()), [published])

    def test_index_queryset_has_each_blog_once(self):
        blog = make_blog(title='First')
        edit(blog, title='Second')
        commit(blog)
        edit(blog, title='Third')
        commit(blog)
        self.assertEqual(list(self.index.index_queryset()), [blog])

    def test_prepare(self):
        blog = make_blog(title='Hello World', summary='A short summary', publish=False)
        add_html(blog, '<p>Some <strong>body</strong> text</p>')
        commit(blog)

        data = self.prepare(blog)
        self.assertEqual(data['title'], 'Hello World')
        self.assertEqual(
            data['get_absolute_url'],
            reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': 'hello-world'}),
        )
        # The text is the rendered post, without markup, plus the title and
        # summary.
        self.assertIn('Some body text', ' '.join(data['text'].split()))
        self.assertNotIn('<', data['text'])
        self.assertIn('Hello World', data['text'])
        self.assertIn('A short summary', data['text'])

    def test_prepare_uses_committed_version(self):
        blog = make_blog(title='Committed', summary='', publish=False)
        add_html(blog, '<p>Committed body</p>')
        commit(blog)
        edit(blog, title='Edited', slug='edited')
        add_html(blog, '<p>Uncommitted body</p>')

        data = self.prepare(blog)
        self.assertEqual(data['title'], 'Committed')
        self.assertTrue(data['get_absolute_url'].endswith('/committed/{}/'.format(blog.pk)))
        self.assertIn('Committed body', data['text'])
        self.assertNotIn('Uncommitted body', data['text'])
        self.assertNotIn('Edited', data['text'])

    def test_prepare_without_summary(self):
        # The summary is optional.
        blog = make_blog(title='No summary')
        data = self.prepare(blog)
        self.assertIn('No summary', data['text'])

    def test_prepare_unpublished(self):
        # Haystack's signal processors may prepare an object that is not in
        # index_queryset, so this must not fail.
        blog = make_blog(title='Draft', publish=False)
        data = self.prepare(blog)
        self.assertFalse(data.get('title'))
        self.assertFalse(data.get('text'))
        self.assertFalse(data.get('get_absolute_url'))

    def test_sends_pre_index_signal(self):
        blog = make_blog()
        senders = []

        def receiver(sender, **kwargs):
            senders.append(sender)

        widgy_pre_index.connect(receiver)
        self.addCleanup(widgy_pre_index.disconnect, receiver)
        self.prepare(blog)
        self.assertEqual(senders, [self.index])
