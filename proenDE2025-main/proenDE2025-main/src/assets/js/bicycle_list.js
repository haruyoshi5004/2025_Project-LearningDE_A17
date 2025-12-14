$(window).on('load', function() {
    var tab = document.getElementById("bike-list-grid")
    var tab1 = document.getElementById("number_page")
    page=1;
    pid = 0;
    tab.innerHTML="";
    tab1.innerHTML = "";
    fetch(`/api/countList`)
        .then(response => response.json())
        .then(data => {
            let con = 0;
            data.forEach(item => {
                con = item.con;
            });
        con = Math.ceil(con / 20) + 1;
        let html = `<select name="page" id = "page-number" class="page-btn">`
        html +=`<option value="">選択してください</option>`;
        for (let i =1; i < con; i++) {
            //tab1.innerHTML += `<button type="button" class="page-btn" data-page="${i}">${i}</button>`;
            html +=`<option value="${i}">${i}ページ</option>`;
        };
        html +=`</select>`;
        tab1.innerHTML+=html;
        $("#page-number").on("change", function() {
                let selected = $(this).val();
                if (selected) {
                    page = selected;
                    loadPage(page);
                }
            });

            // 初期ページを読み込む
            loadPage(page);
        });
    function loadPage(page){
        tab.innerHTML = "";
        fetch(`/api/bike_list?page=${page}`)
            .then(response => response.json())
            .then(data => {
                data.forEach(item => {
                    tab.innerHTML +=`<div class="bike-card" id = ${item.instance_id}>
                    <div class="image-box">
                        <img src="/api/bicycleImages/${item.image_path}" alt="不法駐輪自転車No.${item.bicycle_id}">
                    </div>
                    <div class="text-box">
                        <p>不法駐輪No.${item.bicycle_id}</p>
                    </div>
                    </div>`;
                });
                var box = document.querySelectorAll(".bike-card");
                for(var i = 0; i < box.length; i++) {
                    box[i].addEventListener('click', function() {
                    document.querySelectorAll(".text-box").forEach(el => {
                        el.style.backgroundColor = "#3498db";  // もとに戻す色
                    });
                    this.querySelector(".text-box").style.backgroundColor = 'red';
                    pid = this.id;
                });
            }
        });
            
    };
    $(".detail-button-area").on("click", function () {
        location.href = '/detail?id='+pid;
    });
        
});