from pathlib import Path
import torch
import torchvision.transforms as transforms
from PIL import Image, UnidentifiedImageError
import io
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import DiseaseInfo
from .serializers import DiseaseInfoSerializer
from rest_framework import status

# Load the trained model
MODEL_PATH = Path(__file__).resolve().parent.parent / "model_files" / "model.pth"
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

class PlantDiseaseCNN(torch.nn.Module):
    def __init__(self, num_classes=15):  
        super(PlantDiseaseCNN, self).__init__()
        self.conv1 = torch.nn.Conv2d(3, 32, kernel_size=3, stride=1, padding=1)
        self.conv2 = torch.nn.Conv2d(32, 64, kernel_size=3, stride=1, padding=1)
        self.conv3 = torch.nn.Conv2d(64, 128, kernel_size=3, stride=1, padding=1)
        self.pool = torch.nn.MaxPool2d(kernel_size=2, stride=2, padding=0)
        self.fc1 = torch.nn.Linear(128 * 16 * 16, 256)
        self.fc2 = torch.nn.Linear(256, num_classes)

    def forward(self, x):
        x = self.pool(torch.relu(self.conv1(x)))
        x = self.pool(torch.relu(self.conv2(x)))
        x = self.pool(torch.relu(self.conv3(x)))
        x = x.view(x.shape[0], -1)  
        x = torch.relu(self.fc1(x))
        x = self.fc2(x)
        return x

model = PlantDiseaseCNN(num_classes=15)
if not MODEL_PATH.is_file():
    raise RuntimeError(f"Model checkpoint not found: {MODEL_PATH}")
model.load_state_dict(torch.load(MODEL_PATH, map_location=device, weights_only=True))
model.to(device)
model.eval()


transform = transforms.Compose([
    transforms.Resize((128, 128)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
])

CLASS_LABELS = [
    'Pepper Bell Bacterial Spot', 'Pepper Bell Healthy', 'Potato Early Blight',
    'Potato Late Blight', 'Potato Healthy', 'Tomato Bacterial Spot', 'Tomato Early Blight',
    'Tomato Late Blight', 'Tomato Leaf Mold', 'Tomato Septoria Leaf Spot',
    'Tomato Spider Mites Two-Spotted Spider Mite', 'Tomato Target Spot',
    'Tomato Yellow Leaf Curl Virus', 'Tomato Mosaic Virus', 'Tomato Healthy'
]

@api_view(['POST'])
def detect_disease(request):
    if "image" not in request.FILES:
        return Response({"error": "No image uploaded"}, status=400)

    image_file = request.FILES["image"]
    try:
        image = Image.open(io.BytesIO(image_file.read())).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return Response({"error": "Uploaded file is not a valid image"}, status=400)
    image = transform(image).unsqueeze(0).to(device)

    with torch.no_grad():
        output = model(image)
        probabilities = torch.softmax(output, dim=1)[0]
        confidence, prediction = torch.max(probabilities, dim=0)

    result = CLASS_LABELS[prediction.item()]

    return Response({
        "prediction": result,
        "confidence": round(confidence.item(), 4),
        "model": "PlantDiseaseCNN",
    })



@api_view(['POST', 'GET'])
def diseaseinfo(request):
    if request.method == 'POST':
        data = request.data
        info = DiseaseInfo.objects.create(
            name=data['name'],
            description=data['description'],
            cause=data['cause'],
            symptoms=data['symptoms'],
            prevention=data['prevention'],
            solution=data['solution'],
        )
        serializer = DiseaseInfoSerializer(info, many=False)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    if request.method == 'GET':
        info = DiseaseInfo.objects.all()
        serializer = DiseaseInfoSerializer(info, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)



@api_view(['GET'])
def get_disease(request, name):
    info = get_object_or_404(DiseaseInfo, name=name)
    serializer = DiseaseInfoSerializer(info, many=False)
    return Response(serializer.data)



