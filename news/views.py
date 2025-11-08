from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
import requests
from .models import Article,Category,Bookmark,Comment
from django.db.models import Q
from django.core.paginator import Paginator
from django.views.generic import ListView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from django.views import View
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import default_token_generator
from django.conf import settings
from datetime import timedelta
from django.utils import timezone
from django.db.models import Count
from django.utils.html import strip_tags
from django.http import JsonResponse



GEMINI_API_KEY = "AIzaSyDtKwvI9bGEBCSuI-hk6AdaMvr4WOVnOE0"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-05-20:generateContent?key={GEMINI_API_KEY}"

User = get_user_model()

def register(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        email = request.POST.get('email')
        password = request.POST.get('password')

        # Basic validation
        if not (username and first_name and last_name and email and password):
            messages.error(request, 'Please fill out all fields.')
            return render(request, 'register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already taken.')
            return render(request, 'register.html')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered.')
            return render(request, 'register.html')

        user = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            email=email
        )
        user.set_password(password)
        user.save()

        login(request, user)
        return redirect('home')  # Change to your homepage

    return render(request, 'register.html')

def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('home')
        else:
            messages.error(request, 'Invalid login credentials')
            return render(request, 'login.html')

    return render(request, 'login.html')

def user_logout(request):
    logout(request)
    return redirect('login')


def get_summary_from_gemini(content):
    """Helper function to call the Gemini API."""
    if not content or len(strip_tags(content)) < 200:
        return strip_tags(content) # Return plain text if too short to summarize

    prompt = f"Summarize the following news article in two concise sentences:\n\n---\n\n{strip_tags(content)}"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    try:
        response = requests.post(GEMINI_API_URL, json=payload)
        response.raise_for_status()
        data = response.json()
        return data['candidates'][0]['content']['parts'][0]['text'].strip()
    except Exception as e:
        print(f"Gemini API call failed: {e}")
        return "Sorry, the summary could not be generated at this time."

@login_required
def generate_summary_view(request, article_id):
    article = get_object_or_404(Article, id=article_id)

    # 1. Get the content to summarize.
    content_to_summarize = article.content or article.description

    # 2. Call the Gemini API to generate the summary in real-time.
    summary = get_summary_from_gemini(content_to_summarize)

    # 3. Return the summary directly as a JSON response.
    #    (We no longer save it to the database.)
    return JsonResponse({'summary': summary})



def home(request):
    # Start with the base queryset
    queryset = Article.objects.all().order_by('-published_at')
    
    # --- CORRECTED FILTERING LOGIC ---
    feed_type = request.GET.get('feed', 'all')
    category_slug = request.GET.get('category')
    category_selected = None

    # Priority 1: "For You" feed
    if request.user.is_authenticated and feed_type == 'foryou':
        favorite_categories = request.user.favorite_categories.all()
        if favorite_categories.exists():
            queryset = queryset.filter(category__in=favorite_categories)
        else:
            queryset = queryset.none() # Show no articles if they have no favorites
    
    # Priority 2: Single Category feed
    elif category_slug:
        category_selected = Category.objects.filter(slug=category_slug).first()
        if category_selected:
            queryset = queryset.filter(category=category_selected)
    
    # --- END OF CORRECTED LOGIC ---

    # Search feature (applied after the main filter)
    search_query = request.GET.get('search_query', '')
    if search_query:
        queryset = queryset.filter(
            Q(title__icontains=search_query) | Q(description__icontains=search_query)
        )

    # Pagination
    paginator = Paginator(queryset, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    categories = Category.objects.all()

    # Trending Articles Logic
    liked_articles_exist = Article.objects.filter(likes__isnull=False).exists()
    if liked_articles_exist:
        trending_title = "Trending Now"
        trending_articles = Article.objects.annotate(like_count=Count('likes'))\
                                           .filter(like_count__gt=0)\
                                           .order_by('-like_count', '-published_at')[:5]
    else:
        trending_title = "Latest Articles"
        trending_articles = Article.objects.order_by('-published_at')[:5]

    context = {
        'articles': page_obj,
        'page_obj': page_obj,
        'categories': categories,
        'search_query': search_query,
        'category_selected': category_selected,
        'trending_articles': trending_articles,
        'trending_title': trending_title,
        'feed_type': feed_type,
    }
    return render(request, 'home.html', context)



@login_required
def change_password(request):
    if request.method == 'POST':
        old_password = request.POST.get('old_password')
        new_password = request.POST.get('new_password')
        new_password_confirm = request.POST.get('new_password_confirm')
        
        if not request.user.check_password(old_password):
            messages.error(request, "Old password is incorrect.")
            return render(request, 'change_password.html')
        
        if new_password != new_password_confirm:
            messages.error(request, "New passwords do not match.")
            return render(request, 'change_password.html')
        
        request.user.set_password(new_password)
        request.user.save()
        update_session_auth_hash(request, request.user) 
        messages.success(request, "Password changed successfully.")
        return redirect('home')
    
    return render(request, 'change_password.html')


# def article_detail(request, article_id):
#     article = get_object_or_404(Article, id=article_id)
#     return render(request, 'article_detail.html', {'article': article})



def article_detail(request, article_id):
    """
    Displays a single article and its full comment thread.
    """
    article = get_object_or_404(Article, id=article_id)
    
    # This is the crucial change: We now fetch only the top-level comments
    # (those comments where 'parent' is NULL). The template will then handle
    # fetching and displaying the replies for each of these top-level comments.
    comments = article.comments.filter(parent__isnull=True)
    
    is_bookmarked = False
    if request.user.is_authenticated:
        is_bookmarked = Bookmark.objects.filter(user=request.user, article=article).exists()

    context = {
        'article': article,
        'comments': comments, # Pass only the top-level comments to the template
        'is_bookmarked': is_bookmarked,
    }
    return render(request, 'article_detail.html', context)


# --- 2. REPLACE your existing add_comment function with this ---
@login_required
def add_comment(request, article_id):
    """
    Handles posting both top-level comments and replies.
    """
    article = get_object_or_404(Article, id=article_id)
    if request.method == 'POST':
        comment_text = request.POST.get('text')
        
        # This is the crucial new logic: It checks if the submitted form
        # includes a 'parent_id'. If it does, it means this is a reply.
        parent_id = request.POST.get('parent_id')
        parent_comment = None
        if parent_id:
            parent_comment = Comment.objects.get(id=parent_id)

        if comment_text:
            # When creating the comment, we now pass in the parent_comment.
            # If it's a top-level comment, parent_comment will be None, which is correct.
            Comment.objects.create(
                article=article,
                user=request.user,
                text=comment_text,
                parent=parent_comment 
            )
            messages.success(request, 'Your comment has been posted!')
        else:
            messages.error(request, 'Comment content cannot be empty.')
            
    return redirect('article_detail', article_id=article.id)


@login_required
def like_comment_view(request, comment_id):
    """
    Handles the logic for a user liking or unliking a specific comment.
    """
    comment = get_object_or_404(Comment, id=comment_id)
    user = request.user

    if user in comment.likes.all():
        # If the user has already liked the comment, this click will "unlike" it.
        comment.likes.remove(user)
    else:
        # If the user has not liked the comment, this click will "like" it.
        comment.likes.add(user)

    # Redirect the user back to the article detail page where the comment is.
    return redirect('article_detail', article_id=comment.article.id)




# ADD THIS NEW VIEW
@login_required # Ensures only logged-in users can bookmark
def toggle_bookmark(request, article_id):
    article = get_object_or_404(Article, id=article_id)
    
    # .get_or_create() is perfect for a toggle. It returns the object and a boolean (created).
    # This works because of the `unique_together` constraint in your Bookmark model.
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, article=article)

    if not created:
        # If 'created' is False, the bookmark already existed, so we delete it.
        bookmark.delete()
        messages.info(request, 'Bookmark removed.')
    else:
        # If 'created' is True, the bookmark was just made.
        messages.success(request, 'Article bookmarked!')
        
    return redirect('article_detail', article_id=article.id)


class UserProfileView(LoginRequiredMixin, ListView):
    model = Bookmark
    template_name = 'profile.html'  # We will create this template next
    context_object_name = 'bookmarks'    # The name for the list of bookmarks in the template
    paginate_by = 10                     # Show 10 bookmarks per page

    def get_queryset(self):
        """
        This method filters the bookmarks to only show the ones
        belonging to the currently logged-in user.
        """
        # We order by -saved_at to show the most recently saved articles first.
        # select_related('article') is a performance optimization that fetches
        # the related article data in a single database query.
        return Bookmark.objects.filter(user=self.request.user).select_related('article').order_by('-saved_at')

    def get_context_data(self, **kwargs):
        """
        This method allows us to add extra data to the template.
        We'll add the user object itself.
        """
        context = super().get_context_data(**kwargs)
        context['user'] = self.request.user
        return context


class AboutView(TemplateView):
    template_name = "about.html"




def custom_password_reset_view(request, uidb64=None, token=None):
    """
    An all-in-one view that handles the entire password reset flow without Django Forms.
    """
    # Stage 2 & 3: User has clicked the link from their email
    if uidb64 is not None and token is not None:
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            user = None

        if user is not None and default_token_generator.check_token(user, token):
            # Link is valid.
            if request.method == 'POST':
                new_password1 = request.POST.get('new_password1')
                new_password2 = request.POST.get('new_password2')
                if new_password1 and new_password2 and new_password1 == new_password2:
                    user.set_password(new_password1)
                    user.save()
                    messages.success(request, 'Your password has been reset successfully. Please log in.')
                    return redirect('login')
                else:
                    messages.error(request, 'Passwords do not match. Please try again.')
            
            return render(request, 'news/forgot_password.html', {'stage': 'set_password'})
        else:
            # Link is invalid or has expired
            messages.error(request, 'This password reset link is invalid or has expired.')
            return render(request, 'news/forgot_password.html', {'stage': 'invalid_link'})

    # Stage 1: User is requesting a password reset
    elif request.method == 'POST':
        email = request.POST.get('email')
        associated_users = User.objects.filter(email__iexact=email)
        if associated_users.exists():
            for user in associated_users:
                # Email Sending Logic
                subject = "Reset Your Password for Newzzz"
                email_template_name = "news/password_reset_email_custom.html"
                c = {
                    "email": user.email,
                    'domain': request.get_host(),
                    'site_name': 'Newzzz',
                    "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                    "user": user,
                    'token': default_token_generator.make_token(user),
                    # --- THIS IS THE CORRECTED LINE ---
                    'protocol': 'https' if request.is_secure() else 'http',
                }
                email_content = render_to_string(email_template_name, c)
                send_mail(subject, email_content, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
            
            return render(request, 'news/forgot_password.html', {'stage': 'email_sent'})
        else:
            messages.error(request, "No user is associated with this email address.")
            return render(request, 'news/forgot_password.html', {'stage': 'enter_email', 'error': True})

    # Initial GET request for the "Forgot Password" page
    else:
        return render(request, 'news/forgot_password.html', {'stage': 'enter_email'})


@login_required # This ensures only logged-in users can like articles
def like_article_view(request, article_id):
    """
    Handles the logic for a user liking or unliking an article.
    """
    article = get_object_or_404(Article, id=article_id)
    user = request.user

    if user in article.likes.all():
        # If the user has already liked the article, this click will UNLIKE it.
        article.likes.remove(user)
    else:
        # If the user has not liked the article, this click will LIKE it.
        article.likes.add(user)

    # Redirect the user back to the page they came from.
    return redirect(request.META.get('HTTP_REFERER', 'home'))


class ProfileUpdateView(LoginRequiredMixin, View):
    template_name = 'profile_update.html'

    def get(self, request, *args, **kwargs):
        # This method handles showing the page to the user
        user = request.user
        all_categories = Category.objects.all()
        # Get a list of IDs of the user's current favorite categories
        user_favorite_ids = user.favorite_categories.values_list('id', flat=True)
        
        context = {
            'user': user,
            'all_categories': all_categories,
            'user_favorite_ids': user_favorite_ids,
        }
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        # This method handles what happens when the user clicks "Save Changes"
        user = request.user
        
        # Update personal details from the submitted form
        user.first_name = request.POST.get('first_name', user.first_name)
        user.last_name = request.POST.get('last_name', user.last_name)
        
        # Update profile picture if a new one was uploaded
        if 'profile_pic' in request.FILES:
            user.profile_pic = request.FILES['profile_pic']
        
        # Update favorite categories
        selected_category_ids = request.POST.getlist('favorite_categories')
        user.favorite_categories.set(selected_category_ids) # .set() is a clean way to update a ManyToManyField
            
        user.save()
        messages.success(request, 'Your profile has been updated successfully!')
        return redirect('profile_update')
