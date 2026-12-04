import datetime

from django.test import TestCase
from django.urls import reverse

from widgy.contrib.form_builder.models import Form, FormInput, FormSubmission
from widgy.contrib.page_builder.models import Html, MainContent

from widgy_blog.models import Tag
from widgy_blog.sitemaps import BlogSitemap
from widgy_blog.utils import date_list_to_archive_list

from .utils import (
    commit, edit, make_blog, make_date, make_user, site, tomorrow,
    working_layout,
)


def titles(response):
    return [blog.title for blog in response.context['blog_list']]


def main_content(blog):
    return next(
        child for child in working_layout(blog).get_children()
        if isinstance(child, MainContent)
    )


class ListViewTest(TestCase):
    url = reverse('blog_list')

    def test_empty(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(titles(response), [])

    def test_lists_published_posts_newest_first(self):
        make_blog(title='Old', date=make_date(2019))
        make_blog(title='New', date=make_date(2021))
        make_blog(title='Middle', date=make_date(2020))
        make_blog(title='Draft', publish=False)
        commit(make_blog(title='Scheduled', publish=False), publish_at=tomorrow())

        response = self.client.get(self.url)
        self.assertEqual(titles(response), ['New', 'Middle', 'Old'])
        self.assertContains(response, 'Middle')
        self.assertNotContains(response, 'Draft')

    def test_shows_committed_version(self):
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        self.assertEqual(titles(self.client.get(self.url)), ['Committed'])
        commit(blog)
        self.assertEqual(titles(self.client.get(self.url)), ['Edited'])

    def test_links_to_detail(self):
        blog = make_blog(title='Hello')
        self.assertContains(
            self.client.get(self.url),
            reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': 'hello'}),
        )

    def test_context(self):
        tag = Tag.objects.create(name='News')
        make_blog(date=make_date(2020, 3))
        make_blog(date=make_date(2020, 3, 2))
        make_blog(date=make_date(2019, 12))

        context = self.client.get(self.url).context
        self.assertEqual(list(context['tags']), [tag])
        self.assertIsNone(context['canonical_url'])

        archive = context['blog_archive']
        self.assertEqual([(year.date.year, year.count) for year in archive], [(2020, 2), (2019, 1)])
        self.assertEqual(
            archive[0].get_absolute_url(),
            reverse('blog_archive_year', kwargs={'year': 2020}),
        )
        self.assertEqual(
            archive[0][0].get_absolute_url(),
            reverse('blog_archive_month', kwargs={'year': 2020, 'month': '03'}),
        )


class PaginationTest(TestCase):
    url = reverse('blog_list')

    @classmethod
    def setUpTestData(cls):
        # 25 posts is three pages of ten.
        for i in range(25):
            make_blog(title='Post {:02}'.format(i), date=make_date(2020, 1, i + 1))

    def test_first_page(self):
        response = self.client.get(self.url)
        self.assertEqual(titles(response), ['Post {:02}'.format(i) for i in range(24, 14, -1)])
        self.assertTrue(response.context['is_paginated'])
        self.assertIsNone(response.context['prev_link'])
        self.assertEqual(response.context['next_link'], self.url + '?page=2')

    def test_page_one_is_canonically_the_bare_url(self):
        response = self.client.get(self.url, {'page': 1})
        self.assertEqual(response.context['canonical_url'], self.url)

    def test_middle_page(self):
        response = self.client.get(self.url, {'page': 2})
        self.assertEqual(titles(response)[0], 'Post 14')
        self.assertIsNone(response.context['canonical_url'])
        # The link back to page one is the bare url, not ?page=1.
        self.assertEqual(response.context['prev_link'], self.url)
        self.assertEqual(response.context['next_link'], self.url + '?page=3')

    def test_last_page(self):
        response = self.client.get(self.url, {'page': 'last'})
        self.assertEqual(len(titles(response)), 5)
        self.assertEqual(response.context['prev_link'], self.url + '?page=2')
        self.assertIsNone(response.context['next_link'])

    def test_bad_pages(self):
        self.assertEqual(self.client.get(self.url, {'page': 4}).status_code, 404)
        self.assertEqual(self.client.get(self.url, {'page': 'nope'}).status_code, 404)


class ArchiveViewTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_blog(title='Jan 2020', date=make_date(2020, 1))
        make_blog(title='Feb 2020', date=make_date(2020, 2))
        make_blog(title='Jan 2019', date=make_date(2019, 1))

    def test_year(self):
        response = self.client.get(reverse('blog_archive_year', kwargs={'year': 2020}))
        self.assertEqual(titles(response), ['Feb 2020', 'Jan 2020'])
        self.assertEqual(response.context['archive_date'], datetime.date(2020, 1, 1))

    def test_month(self):
        response = self.client.get(
            reverse('blog_archive_month', kwargs={'year': 2020, 'month': '01'})
        )
        self.assertEqual(titles(response), ['Jan 2020'])
        self.assertEqual(response.context['archive_date'], datetime.date(2020, 1, 1))

    def test_empty_year(self):
        response = self.client.get(reverse('blog_archive_year', kwargs={'year': 2001}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(titles(response), [])


class ArchiveListTest(TestCase):
    def test_groups_by_year_month_and_day(self):
        years = date_list_to_archive_list([
            make_date(2020, 2, 2), make_date(2020, 2, 2, hour=13), make_date(2020, 2, 1),
            make_date(2020, 1, 5),
            make_date(2019, 6, 1),
        ])
        self.assertEqual([(year.date.year, year.count) for year in years], [(2020, 4), (2019, 1)])
        self.assertEqual([(month.date.month, month.count) for month in years[0]], [(2, 3), (1, 1)])
        self.assertEqual([(day.day, day.count) for day in years[0][0]], [(2, 2), (1, 1)])


class TagViewTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.news = Tag.objects.create(name='News')
        cls.other = Tag.objects.create(name='Other')
        make_blog(title='Tagged', tags=[cls.news])
        make_blog(title='Tagged draft', tags=[cls.news], publish=False)
        make_blog(title='Untagged')

    def test_filters_by_tag(self):
        response = self.client.get(self.news.get_absolute_url())
        self.assertEqual(titles(response), ['Tagged'])
        self.assertEqual(response.context['current_tag'], self.news)

    def test_tag_without_posts(self):
        self.assertEqual(titles(self.client.get(self.other.get_absolute_url())), [])

    def test_unknown_tag(self):
        response = self.client.get(reverse('blog_tag', kwargs={'tag': 'missing'}))
        self.assertEqual(response.status_code, 404)

    def test_tags_follow_the_committed_version(self):
        blog = make_blog(title='Retagged', tags=[self.news])
        working_layout(blog).tags.set([self.other])
        self.assertIn('Retagged', titles(self.client.get(self.news.get_absolute_url())))
        commit(blog)
        self.assertNotIn('Retagged', titles(self.client.get(self.news.get_absolute_url())))
        self.assertEqual(titles(self.client.get(self.other.get_absolute_url())), ['Retagged'])


class DetailViewTest(TestCase):
    def detail_url(self, blog, slug):
        return reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': slug})

    def test_renders_content(self):
        blog = make_blog(title='Hello', publish=False)
        main_content(blog).add_child(site, Html, content='<p>Some body text</p>')
        commit(blog)

        response = self.client.get(self.detail_url(blog, 'hello'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<h1>Hello</h1>')
        self.assertContains(response, 'Some body text')
        self.assertEqual(response.context['blog'].title, 'Hello')
        self.assertIn('blog_archive', response.context)

    def test_wrong_slug_redirects(self):
        blog = make_blog(title='Hello')
        self.assertRedirects(
            self.client.get(self.detail_url(blog, 'wrong')),
            self.detail_url(blog, 'hello'),
        )
        # This is how Blog.get_absolute_url gets away with not knowing the
        # slug.
        self.assertRedirects(
            self.client.get(blog.get_absolute_url()),
            self.detail_url(blog, 'hello'),
        )

    def test_unpublished_is_404(self):
        blog = make_blog(title='Hello', publish=False)
        self.assertEqual(self.client.get(self.detail_url(blog, 'hello')).status_code, 404)

    def test_scheduled_is_404(self):
        blog = make_blog(title='Hello', publish=False)
        commit(blog, publish_at=tomorrow())
        self.assertEqual(self.client.get(self.detail_url(blog, 'hello')).status_code, 404)

    def test_missing_is_404(self):
        self.assertEqual(
            self.client.get(reverse('blog_detail', kwargs={'pk': 1, 'slug': 'x'})).status_code,
            404,
        )

    def test_shows_committed_version(self):
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        response = self.client.get(self.detail_url(blog, 'committed'))
        self.assertContains(response, 'Committed')
        self.assertNotContains(response, 'Edited')

    def test_old_slug_redirects_after_recommit(self):
        blog = make_blog(title='First')
        edit(blog, title='Second', slug='second')
        commit(blog)
        self.assertRedirects(
            self.client.get(self.detail_url(blog, 'first')),
            self.detail_url(blog, 'second'),
        )
        self.assertContains(self.client.get(self.detail_url(blog, 'second')), 'Second')


class PreviewViewTest(TestCase):
    def preview_url(self, blog):
        return blog.get_action_links(blog.content.working_copy)[0]['url']

    def test_staff_can_preview_uncommitted_changes(self):
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        self.client.force_login(make_user('staff', is_staff=True))
        response = self.client.get(self.preview_url(blog))
        self.assertContains(response, 'Edited')

    def test_staff_can_preview_never_committed_post(self):
        blog = make_blog(title='Draft', publish=False)
        self.client.force_login(make_user('staff', is_staff=True))
        self.assertContains(self.client.get(self.preview_url(blog)), 'Draft')

    def test_anonymous_is_forbidden(self):
        blog = make_blog()
        self.assertEqual(self.client.get(self.preview_url(blog)).status_code, 403)

    def test_non_staff_is_forbidden(self):
        blog = make_blog()
        self.client.force_login(make_user('visitor'))
        self.assertEqual(self.client.get(self.preview_url(blog)).status_code, 403)

    def test_missing_node_is_404(self):
        blog = make_blog()
        self.client.force_login(make_user('staff', is_staff=True))
        url = reverse('blog_detail_preview', kwargs={'pk': blog.pk, 'root_node_pk': 9999})
        self.assertEqual(self.client.get(url).status_code, 404)


class FormViewTest(TestCase):
    """
    A form_builder form inside a blog post submits to the blog's own form url.
    """
    def setUp(self):
        self.blog = make_blog(title='Hello', publish=False)
        form = main_content(self.blog).add_child(site, Form)
        form_body = form.get_children()[0]
        self.field = form_body.add_child(
            site, FormInput, type='text', label='Name', required=True,
        )
        commit(self.blog)

        self.detail_url = reverse('blog_detail', kwargs={'pk': self.blog.pk, 'slug': 'hello'})
        response = self.client.get(self.detail_url)
        # The committed form is a clone of the one built above, so get it
        # from the page.
        self.form_node = next(
            node for node in response.context['root_node_override'].get_descendants()
            if isinstance(node.content, Form)
        )
        self.form_url = reverse('blog_detail_form', kwargs={
            'pk': self.blog.pk, 'form_node_pk': self.form_node.pk,
        })
        self.response = response

    def test_form_is_rendered_with_blog_action(self):
        self.assertContains(self.response, 'action="{}?from='.format(self.form_url))
        self.assertContains(self.response, 'Name')

    def field_name(self):
        form_class = self.form_node.content.build_form_class()
        return next(iter(form_class.base_fields))

    def test_valid_submission(self):
        response = self.client.post(
            self.form_url + '?from=' + self.detail_url,
            {self.field_name(): 'Ann'},
        )
        self.assertEqual(response.status_code, 302)
        submission = FormSubmission.objects.get()
        self.assertEqual(list(submission.as_dict().values()).count('Ann'), 1)

    def test_invalid_submission_rerenders_the_post(self):
        response = self.client.post(self.form_url, {self.field_name(): ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<h1>Hello</h1>')
        self.assertContains(response, 'This field is required')
        self.assertFalse(FormSubmission.objects.exists())

    def test_get_redirects_back_to_the_post(self):
        self.assertRedirects(
            self.client.get(self.form_url, {'from': self.detail_url}),
            self.detail_url,
        )


class FeedTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.news = Tag.objects.create(name='News')
        cls.tagged = make_blog(
            title='Tagged', tags=[cls.news], description='About the tagged post',
            date=make_date(2020, 5, 17),
        )
        make_blog(title='Untagged')
        make_blog(title='Draft', publish=False)

    def test_feed(self):
        response = self.client.get(reverse('blog_rss_feed'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/rss+xml; charset=utf-8')
        self.assertContains(response, '<title>Tagged</title>')
        self.assertContains(response, '<title>Untagged</title>')
        self.assertNotContains(response, 'Draft')
        self.assertContains(response, 'About the tagged post')
        self.assertContains(response, 'Ann Author')
        self.assertContains(response, '17 May 2020')
        self.assertContains(
            response,
            reverse('blog_detail', kwargs={'pk': self.tagged.pk, 'slug': 'tagged'}),
        )

    def test_tag_feed(self):
        response = self.client.get(reverse('blog_tag_rss_feed', kwargs={'tag': 'news'}))
        self.assertContains(response, '<title>Tagged</title>')
        self.assertNotContains(response, 'Untagged')

    def test_unknown_tag_feed(self):
        response = self.client.get(reverse('blog_tag_rss_feed', kwargs={'tag': 'missing'}))
        self.assertEqual(response.status_code, 404)


class SitemapTest(TestCase):
    def test_items(self):
        blog = make_blog(title='Published', date=make_date(2020, 5, 17))
        make_blog(title='Draft', publish=False)

        sitemap = BlogSitemap()
        items = list(sitemap.items())
        self.assertEqual([item.title for item in items], ['Published'])
        self.assertEqual(sitemap.lastmod(items[0]), make_date(2020, 5, 17))
        self.assertEqual(
            sitemap.location(items[0]),
            reverse('blog_detail', kwargs={'pk': blog.pk, 'slug': 'published'}),
        )
