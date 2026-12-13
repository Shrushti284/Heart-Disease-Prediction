import datetime
from pathlib import Path
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import DoctorForm
from .ml import parse_heart_inputs, train_and_predict
from .models import Doctor, Feedback, Patient, Search_Data

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024


def _validate_image_file(uploaded_file):
    """Validate uploaded image extension and size."""
    if not uploaded_file:
        return None
    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Unsupported image format. Allowed formats: JPG, JPEG, PNG, GIF, WEBP.")
    if uploaded_file.size and uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValueError("Image size must not exceed 5 MB.")
    return uploaded_file


def _is_patient(user):
    return Patient.objects.filter(user=user).exists()


def _is_approved_doctor(user):
    return Doctor.objects.filter(user=user, status=1).exists()


def Home(request):
    return render(request, 'carousel.html')


@login_required(login_url="login_admin")
def Admin_Home(request):
    if not request.user.is_staff:
        messages.error(request, "You are not authorized to access the admin dashboard.")
        return redirect('home')

    dis = Search_Data.objects.all()
    pat = Patient.objects.all()
    doc = Doctor.objects.all()
    feed = Feedback.objects.all()

    d = {
        'dis': dis.count(),
        'pat': pat.count(),
        'doc': doc.count(),
        'feed': feed.count(),
    }
    return render(request, 'admin_home.html', d)


@login_required(login_url="login_admin")
def assign_status(request, pid):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can change doctor approval status.")
        return redirect('home')

    doctor = get_object_or_404(Doctor, id=pid)
    if doctor.status == 1:
        doctor.status = 2
        messages.success(request, 'Selected doctor approval has been withdrawn.')
    else:
        doctor.status = 1
        messages.success(request, 'Selected doctor has been approved.')
    doctor.save()
    return redirect('view_doctor')


@login_required(login_url="login")
def User_Home(request):
    if not _is_patient(request.user) and not request.user.is_staff:
        return redirect('home')
    return render(request, 'patient_home.html')


@login_required(login_url="login")
def Doctor_Home(request):
    if not _is_approved_doctor(request.user) and not request.user.is_staff:
        return redirect('home')
    return render(request, 'doctor_home.html')


def About(request):
    return render(request, 'about.html')


def Contact(request):
    submitted = False
    if request.method == "POST":
        name = request.POST.get('Name', '').strip()
        email = request.POST.get('Email', '').strip()
        subject = request.POST.get('Subject', '').strip()
        message_text = request.POST.get('Message', '').strip()
        if name and email and subject and message_text:
            submitted = True
    return render(request, 'contact.html', {'submitted': submitted})


def Gallery(request):
    return render(request, 'gallery.html')


def Login_User(request):
    error = ""
    if request.method == "POST":
        u = request.POST.get('uname', '').strip()
        p = request.POST.get('pwd', '')
        user = authenticate(username=u, password=p)
        if user is not None:
            if Patient.objects.filter(user=user).exists():
                login(request, user)
                error = "pat1"
            elif Doctor.objects.filter(status=1, user=user).exists():
                login(request, user)
                error = "pat2"
            elif Doctor.objects.filter(user=user).exists():
                error = "notmember"
            else:
                error = "not"
        else:
            error = "not"
    d = {'error': error}
    return render(request, 'login.html', d)


def Login_admin(request):
    error = ""
    if request.method == "POST":
        u = request.POST.get('uname', '').strip()
        p = request.POST.get('pwd', '')
        user = authenticate(username=u, password=p)
        if user is not None and user.is_staff:
            login(request, user)
            error = "pat"
        else:
            error = "not"
    d = {'error': error}
    return render(request, 'admin_login.html', d)


def Signup_User(request):
    error = ""
    error_message = ""
    if request.method == 'POST':
        f = request.POST.get('fname', '').strip()
        l = request.POST.get('lname', '').strip()
        u = request.POST.get('uname', '').strip()
        e = request.POST.get('email', '').strip()
        p = request.POST.get('pwd', '')
        d_raw = request.POST.get('dob', '').strip()
        con = request.POST.get('contact', '').strip()
        add = request.POST.get('add', '').strip()
        user_type = request.POST.get('type', '').strip()
        im = request.FILES.get('image')

        if not all([f, l, u, e, p, d_raw, con, add, user_type]):
            error_message = "All fields are required."
        elif user_type not in {'Patient', 'Doctor'}:
            error_message = "Please select a valid user type."
        elif User.objects.filter(username=u).exists():
            error_message = "Username already exists. Please choose another username."
        elif im is None:
            error_message = "Please upload a profile image."
        else:
            try:
                _validate_image_file(im)
                dob = datetime.date.fromisoformat(d_raw)
                with transaction.atomic():
                    user = User.objects.create_user(
                        email=e,
                        username=u,
                        password=p,
                        first_name=f,
                        last_name=l,
                    )
                    if user_type == "Patient":
                        Patient.objects.create(
                            user=user,
                            contact=con,
                            address=add,
                            image=im,
                            dob=dob,
                        )
                    else:
                        Doctor.objects.create(
                            dob=dob,
                            image=im,
                            user=user,
                            contact=con,
                            address=add,
                            status=2,
                        )
                error = "create"
            except ValueError as exc:
                error_message = str(exc)

    d = {'error': error, 'error_message': error_message}
    return render(request, 'register.html', d)


def Logout(request):
    logout(request)
    return redirect('home')


@login_required(login_url="login")
def Change_Password(request):
    sign = None
    error = ""
    if not request.user.is_staff:
        sign = Patient.objects.filter(user=request.user).first()
        if sign:
            error = "pat"
        else:
            sign = Doctor.objects.filter(user=request.user).first()

    terror = ""
    if request.method == "POST":
        n = request.POST.get('pwd1', '')
        c = request.POST.get('pwd2', '')
        o = request.POST.get('pwd3', '')
        if not request.user.check_password(o):
            terror = "wrong_old"
        elif not n:
            terror = "empty"
        elif c == n:
            request.user.set_password(n)
            request.user.save()
            update_session_auth_hash(request, request.user)
            terror = "yes"
        else:
            terror = "not"

    d = {'error': error, 'terror': terror, 'data': sign}
    return render(request, 'change_password.html', d)


def prdict_heart_disease(list_data):
    """Backward-compatible wrapper returning (test_accuracy_percent, [pred_class])."""
    accuracy, pred_class, _confidence = train_and_predict(list_data)
    return accuracy, [pred_class]


@login_required(login_url="login_admin")
def add_doctor(request, pid=None):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can manage doctor records.")
        return redirect('home')

    doctor = get_object_or_404(Doctor, id=pid) if pid else None
    error_message = ""

    if request.method == "POST":
        form = DoctorForm(request.POST, request.FILES, instance=doctor)
        uploaded_image = request.FILES.get('image')
        try:
            _validate_image_file(uploaded_image)
        except ValueError as exc:
            error_message = str(exc)
            return render(request, 'add_doctor.html', {"doctor": doctor, "error_message": error_message})

        if form.is_valid():
            if not pid:
                username = request.POST.get('username', '').strip()
                password = request.POST.get('password', '')
                first_name = request.POST.get('first_name', '').strip()
                last_name = request.POST.get('last_name', '').strip()
                email = request.POST.get('email', '').strip()

                if not all([username, password, first_name, last_name, email]):
                    error_message = "All doctor account fields are required."
                elif User.objects.filter(username=username).exists():
                    error_message = "Username already exists."
                else:
                    with transaction.atomic():
                        user = User.objects.create_user(
                            password=password,
                            username=username,
                            first_name=first_name,
                            last_name=last_name,
                            email=email,
                        )
                        new_doc = form.save(commit=False)
                        new_doc.user = user
                        new_doc.status = 1
                        new_doc.save()
                    return redirect('view_doctor')
            else:
                new_doc = form.save(commit=False)
                if new_doc.status is None:
                    new_doc.status = 1
                new_doc.save()
                return redirect('view_doctor')
        else:
            error_message = "Please provide valid doctor details."

    d = {"doctor": doctor, "error_message": error_message}
    return render(request, 'add_doctor.html', d)


@login_required(login_url="login")
def add_heartdetail(request):
    error_message = ""
    if request.method == "POST":
        patient = Patient.objects.filter(user=request.user).first()
        if not patient:
            error_message = "Only registered patients can submit heart disease predictions."
            return render(request, 'add_heartdetail.html', {'error_message': error_message})

        try:
            list_data = parse_heart_inputs(request.POST)
            accuracy, pred_class, confidence = train_and_predict(list_data)
        except (ValueError, FileNotFoundError) as exc:
            error_message = str(exc)
            return render(request, 'add_heartdetail.html', {'error_message': error_message})

        Search_Data.objects.create(
            patient=patient,
            prediction_accuracy=str(accuracy),
            result=str(pred_class),
            values_list=str(list_data),
        )
        target_url = reverse(
            'predict_desease',
            kwargs={'pred': str(pred_class), 'accuracy': str(accuracy)},
        )
        query_string = urlencode({'confidence': str(confidence)})
        return redirect(f"{target_url}?{query_string}")

    return render(request, 'add_heartdetail.html', {'error_message': error_message})


@login_required(login_url="login")
def predict_desease(request, pred, accuracy):
    patient = Patient.objects.filter(user=request.user).first()
    if patient and patient.address:
        doctor = Doctor.objects.filter(status=1, address__icontains=patient.address).select_related('user')
    else:
        doctor = Doctor.objects.none()

    confidence = request.GET.get('confidence', '')
    d = {
        'pred': str(pred),
        'accuracy': accuracy,
        'confidence': confidence,
        'doctor': doctor,
    }
    return render(request, 'predict_disease.html', d)


@login_required(login_url="login")
def view_search_pat(request):
    if request.user.is_staff:
        data = Search_Data.objects.select_related('patient__user').all().order_by('-id')
    else:
        doc = Doctor.objects.filter(user=request.user, status=1).first()
        if doc:
            if doc.address:
                data = Search_Data.objects.select_related('patient__user').filter(
                    patient__address__icontains=doc.address
                ).order_by('-id')
            else:
                data = Search_Data.objects.none()
        else:
            patient = Patient.objects.filter(user=request.user).first()
            if patient:
                data = Search_Data.objects.select_related('patient__user').filter(
                    patient=patient
                ).order_by('-id')
            else:
                data = Search_Data.objects.none()
    return render(request, 'view_search_pat.html', {'data': data})


@login_required(login_url="login")
def search_doctor(request):
    t = ""
    tex = ""
    li = []
    doc = Doctor.objects.none()

    if request.method == "POST":
        t = request.POST.get('type', '').strip()
        tex = request.POST.get('tex', '').strip()
        approved_doctors = Doctor.objects.filter(status=1).select_related('user')

        if t == "Name":
            doc = approved_doctors.filter(
                Q(user__first_name__icontains=tex)
                | Q(user__last_name__icontains=tex)
                | Q(user__username__icontains=tex)
            )
            li = list(doc.values_list('user_id', flat=True))
        elif t == "Type":
            doc = approved_doctors.filter(category__icontains=tex)
        elif t == "Address":
            doc = approved_doctors.filter(address__icontains=tex)

    return render(request, 'search_doctor.html', {'t': t, 'doc': doc, 'li': li, 'tex': tex})


@login_required(login_url="login_admin")
def delete_doctor(request, pid):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can delete doctor records.")
        return redirect('home')
    doc = get_object_or_404(Doctor, id=pid)
    user = doc.user
    doc.delete()
    if user and not user.is_staff and not Patient.objects.filter(user=user).exists():
        user.delete()
    return redirect('view_doctor')


@login_required(login_url="login_admin")
def delete_feedback(request, pid):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can delete feedback.")
        return redirect('home')
    fb = get_object_or_404(Feedback, id=pid)
    fb.delete()
    return redirect('view_feedback')


@login_required(login_url="login_admin")
def delete_patient(request, pid):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can delete patient records.")
        return redirect('home')
    pat = get_object_or_404(Patient, id=pid)
    user = pat.user
    pat.delete()
    if user and not user.is_staff and not Doctor.objects.filter(user=user).exists():
        user.delete()
    return redirect('view_patient')


@login_required(login_url="login")
def delete_searched(request, pid):
    record = get_object_or_404(Search_Data, id=pid)
    is_owner = record.patient is not None and record.patient.user_id == request.user.id
    if not (request.user.is_staff or is_owner):
        messages.error(request, "You do not have permission to delete this record.")
        return redirect('view_search_pat')
    record.delete()
    return redirect('view_search_pat')


@login_required(login_url="login_admin")
def View_Doctor(request):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can view all doctor records.")
        return redirect('home')
    doc = Doctor.objects.select_related('user').all()
    d = {'doc': doc}
    return render(request, 'view_doctor.html', d)


@login_required(login_url="login_admin")
def View_Patient(request):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can view all patient records.")
        return redirect('home')
    patient = Patient.objects.select_related('user').all()
    d = {'patient': patient}
    return render(request, 'view_patient.html', d)


@login_required(login_url="login_admin")
def View_Feedback(request):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can view feedback.")
        return redirect('home')
    dis = Feedback.objects.select_related('user').all().order_by('-id')
    d = {'dis': dis}
    return render(request, 'view_feedback.html', d)


@login_required(login_url="login")
def View_My_Detail(request):
    user = request.user
    error = ""
    sign = Patient.objects.filter(user=user).first()
    if sign:
        error = "pat"
    else:
        sign = Doctor.objects.filter(user=user).first()
    if sign is None:
        if user.is_staff:
            return redirect('admin_home')
        return redirect('home')
    d = {'error': error, 'pro': sign}
    return render(request, 'profile_doctor.html', d)


@login_required(login_url="login_admin")
def Edit_Doctor(request, pid):
    if not request.user.is_staff:
        messages.error(request, "Only administrators can edit doctors.")
        return redirect('home')
    doc = get_object_or_404(Doctor, id=pid)
    error = ""
    if request.method == 'POST':
        f = request.POST.get('fname', '').strip()
        l = request.POST.get('lname', '').strip()
        e = request.POST.get('email', '').strip()
        con = request.POST.get('contact', '').strip()
        add = request.POST.get('add', '').strip()
        cat = request.POST.get('type', '').strip()
        im = request.FILES.get('image')
        if im:
            _validate_image_file(im)
            doc.image = im
        doc.user.first_name = f
        doc.user.last_name = l
        doc.user.email = e
        doc.contact = con
        doc.category = cat
        doc.address = add
        doc.user.save()
        doc.save()
        error = "create"
    d = {'error': error, 'doc': doc}
    return render(request, 'edit_doctor.html', d)


@login_required(login_url="login")
def Edit_My_deatail(request):
    terror = ""
    error_message = ""
    user = request.user
    error = ""
    sign = Patient.objects.filter(user=user).first()
    if sign:
        error = "pat"
    else:
        sign = Doctor.objects.filter(user=user).first()

    if sign is None:
        return redirect('home')

    if request.method == 'POST':
        f = request.POST.get('fname', '').strip()
        l = request.POST.get('lname', '').strip()
        e = request.POST.get('email', '').strip()
        con = request.POST.get('contact', '').strip()
        add = request.POST.get('add', '').strip()
        im = request.FILES.get('image')
        try:
            if im:
                _validate_image_file(im)
                sign.image = im
            sign.user.first_name = f
            sign.user.last_name = l
            sign.user.email = e
            sign.contact = con
            if error != "pat":
                sign.category = request.POST.get('type', '').strip()
            sign.address = add
            sign.user.save()
            sign.save()
            terror = "create"
        except ValueError as exc:
            error_message = str(exc)

    d = {'error': error, 'terror': terror, 'error_message': error_message, 'doc': sign}
    return render(request, 'edit_profile.html', d)


@login_required(login_url='login')
def sent_feedback(request):
    terror = None
    if request.method == "POST":
        message_text = request.POST.get('msg', '').strip()
        if message_text:
            Feedback.objects.create(user=request.user, messages=message_text)
            terror = "create"
    return render(request, 'sent_feedback.html', {'terror': terror})
