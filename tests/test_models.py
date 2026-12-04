from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from widgy.contrib.page_builder.models import MainContent, Sidebar
from widgy.models import links

from widgy_blog.models import Blog, BlogLayout, Tag

from .utils import (
    VersionTracker, commit, edit, make_blog, make_user, tomorrow,
    working_layout,
)


class BlogLayoutTest(TestCase):
    def test_slug_defaults_to_title(self):
        blog = make_blog(title='Hello, World!')
        self.assertEqual(working_layout(blog).slug, 'hello-world')

    def test_explicit_slug_is_kept(self):
        blog = make_blog(title='Hello, World!', slug='custom')
        self.assertEqual(working_layout(blog).slug, 'custom')

    def test_meta_title_defaults_to_title(self):
        layout = working_layout(make_blog(title='Title'))
        self.assertEqual(layout.meta_title, 'Title')
        layout.page_title = 'Page title'
        self.assertEqual(layout.meta_title, 'Page title')

    def test_default_children(self):
        layout = working_layout(make_blog())
        self.assertEqual(
            [type(child) for child in layout.get_children()],
            [MainContent, Sidebar],
        )

    def test_owner(self):
        blog = make_blog()
        make_blog(title='Another post')
        published_layout = BlogLayout.objects.published().get(title='A post')
        self.assertEqual(published_layout.owner, blog)

    def test_get_absolute_url(self):
        blog = make_blog(title='Hello')
        published_layout = BlogLayout.objects.published().get()
        self.assertEqual(
            published_layout.get_absolute_url(),
            reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': 'hello'}),
        )


class PublishedTest(TestCase):
    def test_uncommitted_is_not_published(self):
        make_blog(publish=False)
        self.assertFalse(BlogLayout.objects.published().exists())

    def test_committed_is_published(self):
        make_blog(title='Hello')
        self.assertEqual(BlogLayout.objects.published().get().title, 'Hello')

    def test_future_commit_is_not_published(self):
        blog = make_blog(publish=False)
        commit(blog, publish_at=tomorrow())
        self.assertFalse(BlogLayout.objects.published().exists())

    def test_published_is_the_committed_version(self):
        # The working copy can be edited freely without changing what the
        # public sees.
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        self.assertEqual(working_layout(blog).title, 'Edited')
        self.assertEqual(BlogLayout.objects.published().get().title, 'Committed')

    def test_only_latest_commit_is_published(self):
        blog = make_blog(title='First')
        edit(blog, title='Second')
        commit(blog)
        self.assertEqual(
            [layout.title for layout in BlogLayout.objects.published()],
            ['Second'],
        )

    def test_one_layout_per_blog(self):
        make_blog(title='One')
        make_blog(title='Two')
        make_blog(title='Draft', publish=False)
        self.assertEqual(
            sorted(layout.title for layout in BlogLayout.objects.published()),
            ['One', 'Two'],
        )


class BlogTest(TestCase):
    def test_str_and_title_come_from_working_copy(self):
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        blog = Blog.objects.get()
        self.assertEqual(str(blog), 'Edited')
        self.assertEqual(blog.title, 'Edited')

    def test_str_untitled(self):
        self.assertEqual(str(make_blog(title='')), 'untitled')

    def test_author(self):
        author = make_user('someone')
        self.assertEqual(make_blog(author=author).author, author)

    def test_get_absolute_url_resolves(self):
        blog = make_blog()
        self.assertEqual(
            blog.get_absolute_url_with_layout(working_layout(blog)),
            reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': 'a-post'}),
        )
        # get_absolute_url can't know the slug; the detail view redirects.
        self.assertTrue(blog.get_absolute_url().endswith('/{}/'.format(blog.pk)))

    def test_action_links(self):
        blog = make_blog()
        root_node = blog.content.working_copy
        self.assertEqual(blog.get_action_links(root_node), [{
            'type': 'preview',
            'text': 'Preview',
            'url': reverse('blog_detail_preview', kwargs={
                'pk': blog.pk, 'root_node_pk': root_node.pk,
            }),
        }])

    def test_content_is_protected(self):
        blog = make_blog()
        with self.assertRaises(ProtectedError):
            VersionTracker.objects.get(pk=blog.content_id).delete()

    def test_is_linkable(self):
        self.assertIn(Blog, links.link_registry)


class TagTest(TestCase):
    def test_slug_and_url(self):
        tag = Tag.objects.create(name='Big News')
        self.assertEqual(tag.slug, 'big-news')
        self.assertEqual(str(tag), 'Big News')
        self.assertEqual(tag.get_absolute_url(), reverse('blog_tag', kwargs={'tag': 'big-news'}))

    def test_slug_is_unique(self):
        Tag.objects.create(name='News!')
        self.assertNotEqual(Tag.objects.create(name='News?').slug, 'news')
