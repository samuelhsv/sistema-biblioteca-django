from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('', include('biblioteca.urls')),
    path('portal/', include('portal.urls')),
    path('admin/', admin.site.urls),
    path('contas/', include('django.contrib.auth.urls')),
    path('reservas/', include('reservas.urls')),
    path('inventario/', include('inventario.urls')),
]

if 'debug_toolbar' in settings.INSTALLED_APPS:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += debug_toolbar_urls()

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
