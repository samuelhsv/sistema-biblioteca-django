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

if settings.DEBUG:
    urlpatterns += [path('__debug__/', include('debug_toolbar.urls'))]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)