from django.urls import include, path, re_path
from django.contrib import admin

from .widgy_config import widgy_site


def dummy_view(*args, **kwargs):
    pass


urlpatterns = [
    # The widgy editor's own views; the admin's widgy fields link to them.
    path('admin/widgy/', include(widgy_site.urls)),
    path('admin/', admin.site.urls),
    path('blog/', include('widgy_blog.urls')),
    path('widgy-mezzanine/', include('widgy.contrib.widgy_mezzanine.urls')),
    path('mezzanine/', include('mezzanine.urls')),
    # mezzanine.pages.views.page reverses the 'home' url.
    re_path(r'^$', dummy_view, name='home'),
]
