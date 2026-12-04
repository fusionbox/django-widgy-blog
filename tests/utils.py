"""
Helpers for building blog posts in tests.
"""
import datetime

from django.contrib.auth import get_user_model
from django.utils import timezone

from widgy_blog.models import Blog, BlogLayout
from widgy_blog.site import site

User = get_user_model()
VersionTracker = site.get_version_tracker_model()


def make_user(username='author', **kwargs):
    kwargs.setdefault('first_name', 'Ann')
    kwargs.setdefault('last_name', 'Author')
    return User.objects.create_user(username=username, password='password', **kwargs)


def make_date(year=2020, month=1, day=1, hour=12):
    return datetime.datetime(year, month, day, hour, tzinfo=datetime.timezone.utc)


def make_blog(title='A post', publish=True, tags=(), **layout_kwargs):
    """
    Creates a blog post the way the admin does: a layout as the root of a new
    widgy tree, and a Blog that owns it.  The post is only public once its
    tree has been committed, which is what `publish` does.
    """
    if 'author' not in layout_kwargs:
        layout_kwargs['author'] = (
            User.objects.filter(username='author').first() or make_user()
        )
    layout = BlogLayout.add_root(site, title=title, **layout_kwargs)
    layout.tags.set(tags)
    blog = Blog.objects.create(
        content=VersionTracker.objects.create(working_copy=layout.node),
    )
    if publish:
        commit(blog)
    return blog


def commit(blog, **kwargs):
    """
    Commits the blog's working copy.  The tracker is fetched fresh so that the
    commit sees what is in the database, not a stale cached tree.
    """
    return VersionTracker.objects.get(pk=blog.content_id).commit(**kwargs)


def working_layout(blog):
    """The layout being edited, which may be ahead of the published one."""
    return VersionTracker.objects.get(pk=blog.content_id).working_copy.content


def edit(blog, **changes):
    """Changes the working copy's layout without committing."""
    layout = working_layout(blog)
    for name, value in changes.items():
        setattr(layout, name, value)
    layout.save()
    return layout


def tomorrow():
    return timezone.now() + datetime.timedelta(days=1)
