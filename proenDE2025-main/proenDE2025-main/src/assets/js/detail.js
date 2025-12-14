$(window).on('load', function () {
    const params = new URLSearchParams(window.location.search);
    const id = params.get('id');
    fetch(`/api/detectDetail?id=${id}`)
        .then(response => response.json())
        .then(data => {
            let target = data.target;
            let shared = data.shared;
            editDetailInfos(target);
            editMap(data);
            document.getElementById("next").addEventListener("click", function () {
                click_next(target.instance_id);
            });
        });
})

function editMap(data) {
    function addBasePoint(target) {

    }
    function addAroundPoint(sharedCase) {

    }
    let target = data.target;
    console.info(target);
    const center_lat = target.coordinate_y;   // 緯度
    const center_lng = target.coordinate_x
    const map = L.map('map', {
        center: [center_lat, center_lng],
        zoom: 17,
        zoomSnap: 0.5,
        zoomDelta: 0.5,
        zoomAnimation: true,
        minZoom: 10,
        maxZoom: 20,
    })
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        maxZoom: 20,
        minZoom: 10,
    }).addTo(map);
    var markerLayer = L.layerGroup().addTo(map);
    var aroundLayer = L.layerGroup().addTo(map);
    L.marker([center_lat, center_lng]).addTo(markerLayer);
    data.shared.forEach(element => {
        console.info(element);
        L.marker([element.coordinate_y, element.coordinate_x]).addTo(aroundLayer);
    });
}


function editDetailInfos(target) {
    const address = target.address;
    const date = target.detection_time;
    const id = target.bicycle_id;
    const photo = target.image_path;
    setValue('address', address);
    setValue('recorded_date', date);
    setValue('elapsed_time', elapsedTimeFromISOformat(target.detection_time));
    let imgid = document.getElementById("bike-image");
    imgid.src = "/api/bicycleImages/" + photo;
}

function click_next(id) {
    window.location.href = '/edit?id=' + id;
}
function click_delete(id) {
    window.location.href = '/bycycle_list';
}
function setValue(id, value) {
    const el = document.getElementById(id);
    if (!el) return;

    if ("value" in el) {
        el.value = value ?? "";
    } else {
        el.textContent = value ?? "";
    }
}
function elapsedTimeFromISOformat(dateString) {
    const dt = Date.parse(dateString);


    const now = new Date();
    const ms = now - dt;
    const sec = Math.floor(ms / 1000);
    const days = Math.floor(sec / 86400);
    const hours = Math.floor((sec % 86400) / 3600);

    return `${days}日${hours}時間`;
}


