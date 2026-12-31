from django.db import models


class Lookup(models.Model):
    name = models.CharField(max_length=80, unique=True)

    class Meta:
        abstract = True
        ordering = ["id"]

    def __str__(self):
        return self.name


class Department(Lookup):
    is_concerned_dept = models.BooleanField(default=False)


class Zone(Lookup):
    pass


class ClientType(Lookup):
    pass
