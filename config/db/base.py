"""PostgreSQL backend that retries while a sleeping database wakes up."""
import time

from django.db.backends.postgresql import base


class DatabaseWrapper(base.DatabaseWrapper):
    def get_new_connection(self, conn_params):
        for delay in (0.5, 1, 2, 4):
            try:
                return super().get_new_connection(conn_params)
            except base.Database.OperationalError:
                time.sleep(delay)
        return super().get_new_connection(conn_params)
