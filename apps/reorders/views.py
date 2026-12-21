from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import manager_required
from apps.core.pdf import pdf_response, purchase_order_pdf, reorder_reference

from . import services
from .forms import ReorderStatusForm
from .models import ReorderRequest, SupplierNotification


@manager_required
def reorder_list(request):
    reorders = ReorderRequest.objects.select_related("product", "supplier")
    status = request.GET.get("status", "")
    if status in ReorderRequest.Status.values:
        reorders = reorders.filter(status=status)
    else:
        status = ""
    page_obj = Paginator(reorders, 20).get_page(request.GET.get("page"))
    context = {"page_obj": page_obj, "status_choices": ReorderRequest.Status.choices, "current_status": status}
    return render(request, "reorders/reorder_list.html", context)


@manager_required
def reorder_detail(request, pk):
    reorder = get_object_or_404(ReorderRequest.objects.select_related("product", "supplier"), pk=pk)
    return render(
        request, "reorders/reorder_detail.html", {"reorder": reorder, "notifications": reorder.notifications.all()}
    )


@manager_required
@require_POST
def reorder_update_status(request, pk):
    reorder = get_object_or_404(ReorderRequest.objects.select_related("product", "supplier"), pk=pk)
    form = ReorderStatusForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Unknown action.")
        return redirect("reorders:reorder_detail", pk=pk)

    status = form.cleaned_data["status"]
    try:
        if status == ReorderRequest.Status.SENT:
            if services.resend(reorder):
                messages.success(request, f"The order is being sent to {reorder.supplier.name} again. Its status shows below.")
            else:
                if reorder.supplier and reorder.supplier.phone:
                    messages.warning(request, f"{reorder.supplier.name} has no email address. Call {reorder.supplier.phone} or add their email first.")
                else:
                    messages.warning(request, "This product has no supplier with an email address. Add one first.")
        elif status == ReorderRequest.Status.RECEIVED:
            services.mark_received(reorder, user=request.user)
            messages.success(request, f"Marked as received. {reorder.quantity} units added to {reorder.product.name}.")
        else:
            services.mark_cancelled(reorder)
            messages.success(request, "The reorder request was cancelled.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect("reorders:reorder_detail", pk=pk)


@manager_required
def notification_log(request):
    notifications = SupplierNotification.objects.select_related("supplier", "reorder", "reorder__product")
    page_obj = Paginator(notifications, 15).get_page(request.GET.get("page"))
    return render(request, "reorders/supplier_notification_log.html", {"page_obj": page_obj})


@manager_required
def purchase_order_download(request, pk):
    """The same purchase-order PDF that is attached to the supplier email."""
    reorder = get_object_or_404(ReorderRequest.objects.select_related("product", "supplier"), pk=pk)
    return pdf_response(purchase_order_pdf(reorder), f"{reorder_reference(reorder)}.pdf")
