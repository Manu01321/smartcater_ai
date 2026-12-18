"""Authentication, profile self-service, and Caterer directory management views."""

from django.contrib.auth import get_user_model
from rest_framework import generics, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.models import (
    CatererProfile,
    ClientProfile,
    HeadChefProfile,
    SupplierProfile,
)
from apps.accounts.permissions import IsCaterer, IsClient, IsHeadChef, IsSupplier
from apps.accounts.serializers import (
    CatererProfileSerializer,
    ClientProfileSerializer,
    CustomTokenObtainPairSerializer,
    HeadChefProfileSerializer,
    RegisterSerializer,
    SupplierProfileSerializer,
    UserSummarySerializer,
)

User = get_user_model()


class RegisterView(generics.CreateAPIView):
    """Public registration endpoint for Client, Head Chef, and Supplier."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = CustomTokenObtainPairSerializer.get_token(user)
        return Response(
            {
                "user": UserSummarySerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"
    serializer_class = CustomTokenObtainPairSerializer


class RefreshTokenView(TokenRefreshView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"


class LogoutView(APIView):
    """Blacklist the submitted refresh token so it cannot be reused."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"detail": "Refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class CurrentUserView(generics.RetrieveUpdateAPIView):
    """Return or update the authenticated user's basic account details."""

    permission_classes = [IsAuthenticated]
    serializer_class = UserSummarySerializer

    def get_object(self):
        return self.request.user


class MyClientProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsClient]
    serializer_class = ClientProfileSerializer

    def get_object(self):
        profile, _ = ClientProfile.objects.get_or_create(user=self.request.user)
        return profile


class MyCatererProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsCaterer]
    serializer_class = CatererProfileSerializer

    def get_object(self):
        profile, _ = CatererProfile.objects.get_or_create(
            user=self.request.user,
            defaults={"business_name": self.request.user.full_name},
        )
        return profile


class MyHeadChefProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsHeadChef]
    serializer_class = HeadChefProfileSerializer

    def get_object(self):
        profile, _ = HeadChefProfile.objects.get_or_create(user=self.request.user)
        return profile


class MySupplierProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsSupplier]
    serializer_class = SupplierProfileSerializer

    def get_object(self):
        profile, _ = SupplierProfile.objects.get_or_create(
            user=self.request.user,
            defaults={"business_name": self.request.user.full_name},
        )
        return profile


class CatererClientDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Caterer-only directory to inspect registered Clients."""

    permission_classes = [IsCaterer]
    serializer_class = ClientProfileSerializer
    queryset = ClientProfile.objects.select_related("user").order_by("user__full_name")


class CatererHeadChefDirectoryViewSet(viewsets.ModelViewSet):
    """Caterer-only management view for Head Chefs."""

    permission_classes = [IsCaterer]
    serializer_class = HeadChefProfileSerializer
    queryset = HeadChefProfile.objects.select_related("user").order_by("-average_rating")


class CatererSupplierDirectoryViewSet(viewsets.ModelViewSet):
    """Caterer-only management view for Suppliers."""

    permission_classes = [IsCaterer]
    serializer_class = SupplierProfileSerializer
    queryset = SupplierProfile.objects.select_related("user").order_by("business_name")
