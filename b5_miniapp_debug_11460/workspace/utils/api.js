// 订单接口封装（虚构接口地址，无真实凭证）
const BASE_URL = 'https://prod.example.com';

function getOrderDetail(orderId) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${BASE_URL}/api/order/${orderId}`,
      method: 'GET',
      success(res) {
        if (res.statusCode === 200) {
          resolve(res.data);
        } else {
          reject(new Error(`获取订单失败: HTTP ${res.statusCode}`));
        }
      },
      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  });
}

function uploadReceipt(orderId, filePath) {
  return new Promise((resolve, reject) => {
    wx.uploadFile({
      url: `${BASE_URL}/api/order/recript`,
      filePath,
      name: 'receipt',
      formData: { orderId },
      success(res) {
        if (res.statusCode !== 200) {
          reject(new Error(`上传小票失败: HTTP ${res.statusCode}`));
          return;
        }
        let body = res.data;
        if (typeof body === 'string') {
          try {
            body = JSON.parse(body);
          } catch (e) {
            reject(new Error('响应解析失败'));
            return;
          }
        }
        if (body && body.code === 0) {
          resolve(body.data);
        } else {
          reject(new Error('上传小票失败'));
        }
      },
      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  });
}

module.exports = {
  BASE_URL,
  getOrderDetail,
  uploadReceipt,
};