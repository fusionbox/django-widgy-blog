from django.test import TestCase
from django.urls import reverse

from widgy_blog.models import Blog, BlogLayout, Tag

from .utils import edit, make_blog, make_date, make_user, working_layout


class BlogAdminTestCase(TestCase):
    add_url = reverse('admin:widgy_blog_blog_add')
    changelist_url = reverse('admin:widgy_blog_blog_changelist')

    def setUp(self):
        self.user = make_user('admin', is_staff=True, is_superuser=True)
        self.client.force_login(self.user)

    def change_url(self, blog):
        return reverse('admin:widgy_blog_blog_change', args=[blog.pk])

    def post_data(self, **overrides):
        data = {
            'title': 'From the admin',
            'date_0': '2020-05-17',
            'date_1': '10:30:00',
            'author': self.user.pk,
            'summary': 'A summary',
            'description': '',
            'keywords': '',
            'slug': '',
            'page_title': '',
        }
        data.update(overrides)
        return data


class AddTest(BlogAdminTestCase):
    def test_get(self):
        response = self.client.get(self.add_url)
        self.assertEqual(response.status_code, 200)
        # The layout's fields are edited as if they belonged to the blog.
        form = response.context['adminform'].form
        for name in ['title', 'date', 'author', 'image', 'summary', 'tags', 'slug']:
            self.assertIn(name, form.fields)

    def test_post_creates_blog_and_layout(self):
        tag = Tag.objects.create(name='News')
        response = self.client.post(self.add_url, self.post_data(tags=[tag.pk]))
        self.assertRedirects(response, self.changelist_url)

        blog = Blog.objects.get()
        layout = working_layout(blog)
        self.assertEqual(layout.title, 'From the admin')
        self.assertEqual(layout.slug, 'from-the-admin')
        self.assertEqual(layout.summary, 'A summary')
        self.assertEqual(layout.author, self.user)
        self.assertEqual(layout.date.date(), make_date(2020, 5, 17).date())
        self.assertEqual(list(layout.tags.all()), [tag])
        # The default children were created along with the layout.
        self.assertEqual(len(layout.get_children()), 2)

    def test_new_blog_is_not_published(self):
        self.client.post(self.add_url, self.post_data())
        self.assertIsNone(Blog.objects.get().content.head)
        self.assertFalse(BlogLayout.objects.published().exists())

    def test_invalid_post(self):
        response = self.client.post(self.add_url, self.post_data(title=''))
        self.assertEqual(response.status_code, 200)
        self.assertIn('title', response.context['adminform'].form.errors)
        self.assertFalse(Blog.objects.exists())


class ChangeTest(BlogAdminTestCase):
    def test_get_shows_working_copy(self):
        blog = make_blog(title='Committed', summary='The summary')
        edit(blog, title='Edited')

        response = self.client.get(self.change_url(blog))
        self.assertEqual(response.status_code, 200)
        form = response.context['adminform'].form
        self.assertEqual(form.initial['title'], 'Edited')
        self.assertEqual(form.initial['summary'], 'The summary')
        # The widgy editor and its tools are on the page.
        self.assertContains(response, 'widgy')
        self.assertContains(response, blog.get_action_links(blog.content.working_copy)[0]['url'])

    def test_post_edits_working_copy_only(self):
        blog = make_blog(title='Committed')
        tag = Tag.objects.create(name='News')

        response = self.client.post(
            self.change_url(blog),
            self.post_data(title='Edited', slug='edited', tags=[tag.pk]),
        )
        self.assertRedirects(response, self.changelist_url)

        layout = working_layout(blog)
        self.assertEqual(layout.title, 'Edited')
        self.assertEqual(layout.slug, 'edited')
        self.assertEqual(list(layout.tags.all()), [tag])
        # The public still sees what was committed.
        published = BlogLayout.objects.published().get()
        self.assertEqual(published.title, 'Committed')
        self.assertEqual(list(published.tags.all()), [])

    def test_post_can_clear_tags(self):
        blog = make_blog(tags=[Tag.objects.create(name='News')])
        self.client.post(self.change_url(blog), self.post_data())
        self.assertEqual(list(working_layout(blog).tags.all()), [])

    def test_missing_blog(self):
        response = self.client.get(reverse('admin:widgy_blog_blog_change', args=[9999]))
        self.assertIn(response.status_code, [302, 404])


class ChangeListTest(BlogAdminTestCase):
    def blogs(self, **params):
        response = self.client.get(self.changelist_url, params)
        self.assertEqual(response.status_code, 200)
        return sorted(str(blog) for blog in response.context['cl'].result_list)

    def test_lists_all_blogs(self):
        make_blog(title='Published')
        make_blog(title='Draft', publish=False)
        self.assertEqual(self.blogs(), ['Draft', 'Published'])

    def test_shows_working_copy_title_and_author(self):
        blog = make_blog(title='Committed')
        edit(blog, title='Edited')
        response = self.client.get(self.changelist_url)
        self.assertContains(response, 'Edited')
        self.assertContains(response, str(blog.author))

    def test_published_filter(self):
        make_blog(title='Published')
        make_blog(title='Draft', publish=False)
        edited = make_blog(title='Published then edited')
        edit(edited, title='Published then edited')

        self.assertEqual(self.blogs(is_published='1'), ['Published', 'Published then edited'])
        self.assertEqual(self.blogs(is_published='0'), ['Draft'])

    def test_author_filter(self):
        ann = make_user('ann')
        bob = make_user('bob')
        make_blog(title="Ann's", author=ann)
        make_blog(title="Bob's", author=bob)
        # The filter goes by the working copy's author.
        reassigned = make_blog(title='Reassigned', author=ann)
        edit(reassigned, author=bob)

        self.assertEqual(self.blogs(author=ann.pk), ["Ann's"])
        self.assertEqual(self.blogs(author=bob.pk), ["Bob's", 'Reassigned'])

    def test_requires_staff(self):
        self.client.force_login(make_user('visitor'))
        response = self.client.get(self.changelist_url)
        self.assertEqual(response.status_code, 302)


class DeleteTest(BlogAdminTestCase):
    def test_delete(self):
        blog = make_blog()
        url = reverse('admin:widgy_blog_blog_delete', args=[blog.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertRedirects(self.client.post(url, {'post': 'yes'}), self.changelist_url)
        self.assertFalse(Blog.objects.exists())


class TagAdminTest(BlogAdminTestCase):
    def test_add(self):
        response = self.client.post(reverse('admin:widgy_blog_tag_add'), {'name': 'Big News'})
        self.assertRedirects(response, reverse('admin:widgy_blog_tag_changelist'))
        self.assertEqual(Tag.objects.get().slug, 'big-news')
