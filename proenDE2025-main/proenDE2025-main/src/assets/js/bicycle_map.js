$(window).on('load', function() {
    var map = L.map('map', {
        center: [35.466, 139.622],
        zoom: 17,
        zoomSnap: 0.5,
        zoomDelta: 0.5,
        zoomAnimation: true,
        minZoom: 10,
        maxZoom: 20,
    });


    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        maxZoom: 30,  // ← 追加
        minZoom: 10,
    }).addTo(map);
    // 右下固定の凡例画像を追加
    var LegendImageControl = L.Control.extend({
        onAdd: function(map) {
            var div = L.DomUtil.create('div', 'leaf_img');
            div.innerHTML = `<img src="/image/icon2.png" alt="凡例">`;
            return div;
        },
        onRemove: function(map) {}
    });

    // マップに追加（右下固定）
    new LegendImageControl({ position: 'bottomright' }).addTo(map);

    var markerLayer = L.layerGroup().addTo(map);
    var cn,ne;
    var radius;
    let currentController = null;
    map.on("moveend zoomend", function() {
            showBounds();
            get_radius();
            data_search();
        });



    function data_search() { 
        if (!cn) return;
        if (currentController) {
            currentController.abort();
        }

        // ✅ ② 新しいAbortControllerを作成
        currentController = new AbortController();
        const signal = currentController.signal;
        markerLayer.clearLayers();
        fetch(`/api/map?coordinate_y=${cn.lat}&coordinate_x=${cn.lng}&radius=${radius}`, { signal })
            .then(response => response.json())
            .then(data => {
                data.forEach(item => {
                    const lat = item.coordinate_y; // 緯度(latitude)
                    const lng = item.coordinate_x; // 経度(longitude)
                    L.marker([lat, lng], {opacity: getOpacity(item)}, {
                        icon: L.icon({
                            iconUrl: `/image/map_${getColor(item)}.png`,
                            iconSize: [25, 41],
                            iconAnchor: [12, 41],
                        })
                    })
                       .addTo(markerLayer)
                        .on("click", function() {
                            document.getElementById("info-area").innerHTML = `
                                <div class="info-details">
                                    <div class="info-item">
                                        <div class="label-box">発見日時</div>
                                        <div class="data-box1">${item.detection_time}</div>
                                    </div>
                                    <div class="info-item">
                                        <div class="label-box pink-bg">住所</div>
                                        <div class="data-box2">${item.address}</div>
                                    </div>
                                </div>
                                <div class="bike-image-box">
                                    <h3 class="info-title">自転車画像</h3>
                                    <img src="/api/bicycleImages/${item.image_path}" alt="自転車画像">
                                </div>
                                <div class="detail-button-area">
                                    <a href="/detail?id=${item.instance_id}" class="detail-button">詳細表示へ</a>
                                </div>
                                <footer class="credit-footer">
                                    データ提供：© Yahoo Japan
                                </footer>`;
                        });
                });
            })
            .catch(error => console.error("エラー:", error));
    }

    function showBounds() {
        cn = map.getCenter();
        ne = map.getBounds().getNorthEast();
    }
    function get_radius(){
        if (!cn || !ne) return 0;
    // ✅ 中心から画面左下（南西端）までの距離を半径とする
        radius = map.distance(cn, ne);
        up_x = radius * 10;
        ron_x = Math.ceil(up_x)
        radius = ron_x / 10
    }
    function getColor(item) {
        const flag = item.handled_flg;
        if (flag) {
            return "red";
        }
        return "blue";
    }
    function getOpacity(item) {
        const flag = item.isAbandoned;
        if (flag) {
            return 1.0;
        }
        return 0.4;
    }





    showBounds();
    get_radius();
    data_search();
});
