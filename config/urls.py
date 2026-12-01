from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import include, path


def health_check(request):
    return HttpResponse("MDMS OK", content_type="text/plain")


urlpatterns = [
    path("", lambda r: redirect("deals:catalog"), name="home"),
    path("admin/", admin.site.urls),
    path("health/", health_check, name="health_check"),
    path("accounts/", include("apps.accounts.urls")),
    path("merchant/", include("apps.merchants.urls")),
    path("deals/", include("apps.deals.urls")),
    path("moderation/", include("apps.moderation.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
