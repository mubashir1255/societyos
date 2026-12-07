from apps.core.ui import respond
from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect

from apps.core.permissions import RESIDENT_ROLES
from apps.core.scope import scoped
from apps.core.services import audit, notify, require

from .models import Activity


class CommentForm(forms.Form):
    message = forms.CharField(widget=forms.Textarea, max_length=5000)
    internal = forms.BooleanField(required=False)


@login_required
def comment(request, pk):
    require(request.user, "complaints", "view")
    complaint = get_object_or_404(scoped(request, "complaints"), pk=pk)
    form = CommentForm(request.POST or None)
    if request.user.role in RESIDENT_ROLES:
        del form.fields["internal"]
    if request.method == "POST" and form.is_valid():
        activity = Activity.objects.create(
            society=request.society,
            complaint=complaint,
            author=request.user,
            message=form.cleaned_data["message"],
            internal=form.cleaned_data.get("internal", False),
        )
        audit(
            request.user, "complaint.comment", activity, {"internal": activity.internal}
        )
        if not activity.internal and request.user != complaint.reporter:
            notify(complaint.reporter, "New complaint comment", complaint.title)
        return redirect("/app/complaints/" + str(pk) + "/")
    return respond(
        request, "form", {"form": form, "title": "Comment on " + complaint.title}
    )
