Rails.application.routes.draw do
  get "up" => "rails/health#show", as: :rails_health_check

  resources :members, only: %i[show]
  post "members/:member_id/visit_logs", to: "members#create_visit_log", as: :member_visit_logs
end
