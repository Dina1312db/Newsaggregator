from django.urls import path
from django.views.generic import TemplateView
from .views import like_comment_view,generate_summary_view,ProfileUpdateView,like_article_view,register, user_login, user_logout, home,change_password,article_detail,toggle_bookmark,add_comment,UserProfileView,AboutView, custom_password_reset_view

urlpatterns = [
    path('', home, name='home'),
    path('register/', register, name='register'),
    path('login/', user_login, name='login'),
    path('change_password/', change_password, name='change_password'),
    path('logout/', user_logout, name='logout'),
    path('article/<int:article_id>/', article_detail, name='article_detail'),
    path('article/<int:article_id>/bookmark/', toggle_bookmark, name='toggle_bookmark'),
    path('article/<int:article_id>/comment/', add_comment, name='add_comment'),
    path("profile/", UserProfileView.as_view(), name="user_profile"),
    path('about/', AboutView.as_view(), name='about'),
    path('forgot-password/', custom_password_reset_view, name='forgot_password'),
    path('reset/<uidb64>/<token>/', custom_password_reset_view, name='password_reset_confirm'),
    path('like/article/<int:article_id>/', like_article_view, name='like_article'),
    path('profile/edit/', ProfileUpdateView.as_view(), name='profile_update'),
    path('summarize/article/<int:article_id>/',generate_summary_view, name='generate_summary'),
    path('like/comment/<int:comment_id>/', like_comment_view, name='like_comment'),
    path('offline/', TemplateView.as_view(template_name='news/offline_articles.html'), name='offline_articles')
]
