from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, role="prime_admin", status="approved")
        return self.create_user(email, password, **extra)

    def get_by_natural_key(self, email):
        return self.get(email__iexact=email)


class User(AbstractUser):
    username = None
    email = models.EmailField("email address", unique=True)

    class Role(models.TextChoices):
        PRIME_ADMIN = "prime_admin", "Prime Admin"
        DEPT_ADMIN = "dept_admin", "Dept Admin"
        CRM = "crm", "CRM Employee"
        DEPT_EMPLOYEE = "dept_employee", "Dept Employee"

    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    full_name = models.CharField(max_length=120, blank=True)
    contact_number = models.CharField(max_length=20, blank=True)
    avatar = models.ImageField("profile picture", upload_to="avatars/", blank=True)
    department = models.ForeignKey("departments.Department", null=True, blank=True, on_delete=models.PROTECT)
    designation = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=100, blank=True)
    zone = models.ForeignKey("departments.Zone", null=True, blank=True, on_delete=models.PROTECT)
    supervisor_name = models.CharField("Supervisor's name", max_length=120, blank=True)
    role = models.CharField(max_length=20, choices=Role, blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)

    @property
    def is_approved(self):
        return self.is_superuser or self.status == self.Status.APPROVED

    @property
    def is_prime_admin(self):
        return self.is_superuser or (self.is_approved and self.role == self.Role.PRIME_ADMIN)

    @property
    def details_complete(self):
        return bool(self.designation and self.location and self.zone_id and self.supervisor_name)

    @property
    def profile_complete(self):
        return bool(self.full_name and self.contact_number and self.department_id)

    def __str__(self):
        return self.full_name or self.email

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    class Meta(AbstractUser.Meta):
        constraints = [models.UniqueConstraint(Lower("email"), name="user_email_ci_unique"),
                       models.UniqueConstraint(fields=["department"], name="one_active_dept_admin",
                                               condition=models.Q(role="dept_admin", is_active=True))]
