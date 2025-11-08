from django.contrib import admin
from .models import Article, Category, Comment, Source, Bookmark,User
admin.site.site_header = "News Aggregator Admin"
admin.site.site_title = "News Aggregator Admin Portal"

admin.site.register(Article)
admin.site.register(Category)
admin.site.register(Comment)
admin.site.register(Source)
admin.site.register(Bookmark)
admin.site.register(User)


