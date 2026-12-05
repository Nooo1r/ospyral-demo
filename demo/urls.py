from django.urls import include, path
from django.views.generic import RedirectView
from users.views import profile

from . import ui, views

urlpatterns = [
    path("", include("demo.original_urls")),
    path("demo/", RedirectView.as_view(pattern_name="home", permanent=True), name="demo_launcher"),
    path("demo/enter/<str:role>/", ui.enter_demo, name="enter_demo"),
    path("orders/<int:order_id>/", ui.order_detail, name="demo_order"),
    path("private-media/<path:filename>", ui.media, name="demo_media"),
    # Compatibility links from the first demo version lead to the original UI.
    path("catalog/", RedirectView.as_view(pattern_name="catalog_text_products", query_string=True), name="catalog"),
    path("library/", RedirectView.as_view(pattern_name="my_purchases"), name="library"),
    path("wallet/", RedirectView.as_view(pattern_name="wallets"), name="wallet"),
    path("user/<str:username>/", profile.user_profile_view, name="profile"),
    path("works/<str:kind>/<int:pk>/", ui.detail, name="detail"),
    path("works/<str:kind>/<int:pk>/checkout/", ui.checkout, name="checkout"),
    path("works/<str:kind>/<int:pk>/buy/", views.buy, name="buy"),
    path("works/<str:kind>/<int:pk>/download/", views.download, name="download"),
    path("art/<int:pk>/<str:variant>/", views.image, name="image"),
    path("logout/", ui.logout_view, name="logout"),
    path("create/", profile.create_product_hub, name="create"),
    path("health/", views.health, name="health"),
]
